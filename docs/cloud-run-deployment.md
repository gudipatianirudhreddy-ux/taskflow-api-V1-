# Deploy TaskAPI to Google Cloud Run

This guide deploys the existing FastAPI application as a container. It keeps PostgreSQL/Supabase as the persistent database and stores LangGraph checkpoint state in PostgreSQL. Cloud Run instances must remain stateless.

## 1. Prepare the Google Cloud project

Choose a Google Cloud project and a region close to your users and database. For users in India, `asia-south1` (Mumbai) is a reasonable starting point; compare its network latency with the Supabase database region before selecting it.

```bash
export PROJECT_ID="YOUR_GCP_PROJECT_ID"
export REGION="asia-south1"
export REPOSITORY="taskapi"
export IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/taskapi:cloud-run-ready"

gcloud config set project "$PROJECT_ID"

gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com

gcloud artifacts repositories create "$REPOSITORY" \
  --repository-format=docker \
  --location="$REGION" \
  --description="TaskAPI Cloud Run images"
```

## 2. Create secrets

Use Secret Manager for credentials; do not commit a real `.env` file or put secret values in source control.

Create Secret Manager secrets for at least:

- `taskapi-database-url` → `DATABASE_URL`
- `taskapi-jwt-secret` → `SECRET_KEY`
- `taskapi-session-secret` → `SESSION_SECRET_KEY`
- `taskapi-google-client-secret` → `GOOGLE_CLIENT_SECRET`
- `taskapi-groq-api-key` → `GROQ_API_KEY`

Also configure the Gmail API secrets when email invitations are enabled: `GMAIL_CLIENT_SECRET` and `GMAIL_REFRESH_TOKEN`. The Gmail sender address and client ID are configuration values, but protect them as appropriate for your environment.

Grant the Cloud Run runtime service account `roles/secretmanager.secretAccessor` on these secrets. Use independent, randomly generated JWT and session secrets. `GOOGLE_CLIENT_ID`, the frontend URLs, and non-secret settings are supplied as ordinary environment variables.

The example variable names and defaults are in [../.env.example](../.env.example).

## 3. Build the container

Run this from the repository root. The Dockerfile installs the locked dependencies with uv and starts Uvicorn on Cloud Run's injected `PORT`.

```bash
gcloud builds submit --tag "$IMAGE" .
```

## 4. Run database migrations once

Do not run Alembic migrations in every web instance's startup path. Deploy a one-off Cloud Run Job using the same image; it runs the migration command once against the configured database.

```bash
gcloud run jobs deploy taskapi-migrate \
  --image "$IMAGE" \
  --region "$REGION" \
  --command alembic \
  --args upgrade,head \
  --set-secrets DATABASE_URL=taskapi-database-url:latest

gcloud run jobs execute taskapi-migrate --region "$REGION" --wait
```

Review the job logs and confirm it completed successfully before sending traffic to the web service. Never run `alembic downgrade` against production as a deployment shortcut.

## 5. Deploy the API

Update the example frontend URL and OAuth values for your actual deployment. Add your native deep-link redirect only if the mobile login flow is enabled.

```bash
gcloud run deploy taskapi \
  --image "$IMAGE" \
  --region "$REGION" \
  --port 8080 \
  --allow-unauthenticated \
  --cpu 1 \
  --memory 1Gi \
  --concurrency 10 \
  --max-instances 3 \
  --timeout 300 \
  --set-env-vars ALGORITHM=HS256,ACCESS_TOKEN_EXPIRE_MINUTES=20,REFRESH_TOKEN_EXPIRE_DAYS=7,APP_TIMEZONE=Asia/Kolkata,FRONTEND_URL=https://YOUR_FRONTEND_DOMAIN,ALLOWED_ORIGINS=https://YOUR_FRONTEND_DOMAIN,COOKIE_SECURE=true,COOKIE_SAMESITE=none,GOOGLE_CLIENT_ID=YOUR_GOOGLE_CLIENT_ID,GMAIL_SENDER_EMAIL=YOUR_GMAIL_ADDRESS,GMAIL_CLIENT_ID=YOUR_GMAIL_CLIENT_ID,NATIVE_REDIRECT_URL=multido://auth/callback,DB_POOL_SIZE=3,DB_MAX_OVERFLOW=2,CHECKPOINT_POOL_MIN_SIZE=0,CHECKPOINT_POOL_MAX_SIZE=3 \
  --set-secrets DATABASE_URL=taskapi-database-url:latest,SECRET_KEY=taskapi-jwt-secret:latest,SESSION_SECRET_KEY=taskapi-session-secret:latest,GOOGLE_CLIENT_SECRET=taskapi-google-client-secret:latest,GROQ_API_KEY=taskapi-groq-api-key:latest
```

If Gmail invitations are active, add the Gmail client secret and refresh token to `--set-secrets`. Ensure the runtime service account can access every referenced secret.

Cloud Run's `--allow-unauthenticated` allows mobile/web clients to reach the API; TaskAPI's own JWT/OAuth authorization must still protect private endpoints. Do not disable application authentication.

## 6. Update Google OAuth settings

After deployment, get the service URL:

```bash
gcloud run services describe taskapi --region "$REGION" --format="value(status.url)"
```

Add the exact callback URL `https://YOUR_SERVICE_URL/auth/google/callback` to the authorized redirect URIs for the Google OAuth client. Check the native callback flow separately if it is used.

For a frontend on a different site, `COOKIE_SECURE=true` and `COOKIE_SAMESITE=none` are needed for cross-site cookies. Set `ALLOWED_ORIGINS` to the exact trusted frontend origins; do not use a wildcard when credentials are enabled.

## 7. Verify deployment

```bash
SERVICE_URL="$(gcloud run services describe taskapi --region "$REGION" --format='value(status.url)')"
curl --fail "$SERVICE_URL/health"
```

Expected response:

```json
{"status":"ok"}
```

Then test Swagger, Google OAuth, JWT-protected task and group endpoints, invitations, and AI conversations. Confirm that a new AI conversation survives a new request and that a human-approval interrupt can resume using the same thread ID.

## Connection and concurrency planning

The current code defaults to at most **5 SQLAlchemy connections** per instance (pool size 3 + overflow 2) and **3 LangGraph checkpoint connections** per instance. With `--max-instances 3`, that is a theoretical upper bound of 24 application connections, before migration jobs or other clients. Check your PostgreSQL provider's connection limit and include all services that share the database.

The initial `--concurrency 10` is a conservative starting point, not a measured optimum. Load-test the task endpoints and AI endpoints separately, inspect Cloud Run instance count, latency and database connection use, then tune concurrency, pool sizes, and max instances together. AI requests can hold database/checkpoint resources while waiting on the model provider, so they should not be treated as equivalent to a short CRUD request.

## Operational notes

- The `/health` route is a liveness check. The FastAPI lifespan opens the checkpoint pool and runs LangGraph's idempotent checkpoint schema setup before the app starts serving requests.
- Keep normal Alembic schema changes in the one-off migration job, not in each web instance.
- Store all persistent task, group, conversation, and checkpoint data in PostgreSQL. Do not rely on a Cloud Run instance's local filesystem.
- Review model-provider timeouts/rate limits separately; Cloud Run hosting does not remove Groq rate limits.
- Reassess database pooling and max instances before increasing Cloud Run concurrency.

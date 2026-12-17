from sqlalchemy import Column,BigInteger,String,Boolean,DateTime, text,ForeignKey,UniqueConstraint, Enum,Integer
from sqlalchemy.orm import relationship
# pyrefly: ignore [missing-import]
from . database import Base
from sqlalchemy.sql import func
# from sqlalchemy.ext.declarative import declarative_base
import enum
from sqlalchemy.orm import relationship, backref
class InvitationStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"
    expired = "expired"

class Role(str, enum.Enum):
    member="member"
    admin="admin"
    owner="owner"
class Priority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"

# Base=declarative_base()
# metadata=Base.metadata
class tasks(Base):
    __tablename__="Tasks"
    id=Column(BigInteger, primary_key=True, nullable=False)
    title=Column(String, nullable=False)
    content=Column(String, nullable=False)
    priority= Column(Enum(Priority),nullable=False,default=Priority.MEDIUM,server_default="MEDIUM")
    due_date=Column(DateTime,nullable=True)
    completed=Column(Boolean, nullable=False, server_default="False")
    created_at=Column(DateTime(timezone=True),nullable=False, server_default=text('now()'))

    updated_at=Column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())
    users_id=Column(BigInteger,ForeignKey("users.id", ondelete='CASCADE'))
    estimated_duration = Column(Integer, nullable=True)

class subtasks(Base):
    __tablename__="Subtasks"
    id=Column(BigInteger, primary_key=True, nullable=False)
    title=Column(String, nullable=False)
    content=Column(String, nullable=True)
    completed=Column(Boolean, nullable=False, server_default="False")
    due_date = Column(DateTime, nullable=True)
    created_at=Column(DateTime(timezone=True),nullable=False, server_default=text('now()'))
    updated_at=Column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())
    task_id=Column(BigInteger,ForeignKey("Tasks.id", ondelete='CASCADE'))
    
class Users(Base):
    __tablename__="users"
    id=Column(BigInteger, primary_key=True, nullable=False)
    username=Column(String, nullable=False)
    email=Column(String,nullable=False,unique=True)
    google_id=Column(String,nullable=False,unique=True)
    created_at=Column(DateTime(timezone=True), nullable=False, server_default=text('now()'))

class Groups(Base):
    __tablename__="Group"
    id=Column(BigInteger, primary_key=True, nullable=False)
    name=Column(String, nullable=False)
    description=Column(String, nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    updated_at=Column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())
    owners_id=Column(BigInteger,ForeignKey("users.id", ondelete='CASCADE'))
    in_app_group_invitations=relationship("InGroupInvitation",back_populates="group",cascade="all, delete-orphan",passive_deletes=True)

class Members(Base):
    __tablename__="GroupMembers"
    __table_args__ = (
        UniqueConstraint(
            "group_id",
            "user_id",
            name="uq_group_member"
        ),
    )
    id=Column(BigInteger,primary_key=True,nullable=False)
    group_id=Column(BigInteger,ForeignKey("Group.id", ondelete='CASCADE'))
    user_id=Column(BigInteger,ForeignKey("users.id", ondelete='CASCADE')) 
    role=Column(Enum(Role), nullable=False, default=Role.member.value)
    joined_at=Column(DateTime(timezone=True), server_default=text('now()'))
class GroupInvitation(Base):
    __tablename__ = "group_invitations"

    id = Column(BigInteger, primary_key=True, nullable=False)
    group_id = Column(BigInteger, ForeignKey("Group.id", ondelete="CASCADE"), nullable=False)
    email = Column(String(255), nullable=False)
    invited_by = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token = Column(String(255), unique=True, nullable=False)
    status = Column(Enum(InvitationStatus), nullable=False, default=InvitationStatus.pending.value)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    group = relationship("Groups")
    inviter = relationship("Users", foreign_keys=[invited_by], backref="sent_invitations")

class GroupTask(Base):
    __tablename__ = "group_tasks"

    id = Column(BigInteger, primary_key=True, index=True)

    title = Column(String, nullable=False)
    description = Column(String, nullable=True)

    completed = Column(Boolean, nullable=False, default=False, server_default=text("false"))

    group_id = Column(
        BigInteger,
        ForeignKey("Group.id", ondelete="CASCADE"),
        nullable=False
    )

    assigned_to = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    assignments=relationship("GroupTaskAssignment",back_populates="task",cascade="all, delete-orphan")
    priority= Column(Enum(Priority),nullable=False,default=Priority.MEDIUM,server_default="MEDIUM")
    due_date=Column(DateTime,nullable=True)

    created_by = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )


    created_at = Column(
        DateTime(timezone=True),
        server_default=text("now()")
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=text("now()"),
        onupdate=func.now()
    )
    assignee = relationship(
        "Users",
        foreign_keys=[assigned_to]
    )
    estimated_duration = Column(Integer, nullable=True)

class GroupSubtask(Base):
    __tablename__ = "group_subtasks"

    id = Column(BigInteger, primary_key=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    completed = Column(Boolean, nullable=False, server_default="False")
    due_date = Column(DateTime, nullable=True)
    group_task_id = Column(
        BigInteger,
        ForeignKey("group_tasks.id", ondelete="CASCADE"),
        nullable=False
    )
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    updated_at=Column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())
class AIConversation(Base):
    __tablename__="ai_conversations"
    thread_id = Column(String(36), primary_key=True, nullable=False)
    user_id=Column(BigInteger,ForeignKey("users.id", ondelete='CASCADE'),nullable=False)
    title=Column(String(200),nullable=False,default="New chat")
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    updated_at=Column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())
    


class InGroupInvitation(Base):
    __tablename__ = "in_app_group_invitation"
    id=Column(BigInteger, primary_key=True,nullable=False,autoincrement=True)
    group_id=Column(BigInteger,ForeignKey("Group.id", ondelete='CASCADE'),nullable=False,index=True)
    invited_user_id=Column(BigInteger, ForeignKey("users.id", ondelete='CASCADE'),nullable=False)
    invited_by=Column(BigInteger, ForeignKey("users.id", ondelete='CASCADE'),nullable=False)
    status=Column(Enum(InvitationStatus, name="in_app_invitation_status"),nullable=False,server_default="pending")
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=text('now()'))
    role=Column("invited_role",Enum(Role, name="role"), nullable=False, server_default="member")
    responded_at=Column(DateTime(timezone=True),nullable=True)
    expires_at=Column(DateTime(timezone=True),nullable=False)
    group = relationship("Groups",back_populates="in_app_group_invitations")
    inviter = relationship("Users", foreign_keys=[invited_by])


class NativeLoginCode(Base):
    __tablename__="native_login_codes"
    id=Column(BigInteger, primary_key=True, nullable=False)
    user_id=Column(BigInteger,ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    code_hash=Column(String, nullable=False, unique=True, index=True)
    expires_at=Column(DateTime(timezone=True), nullable=False)
    created_at=Column(DateTime(timezone=True),server_default=text("now()"), nullable=False)
    

class GroupTaskAssignment(Base):
    __tablename__ ="group_task_assignment"
    id = Column(BigInteger, primary_key=True, nullable=False,autoincrement=True)
    task_id = Column(BigInteger, ForeignKey("group_tasks.id", ondelete="CASCADE"),nullable=False)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"),nullable=False)
    completed = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    assigned_at = Column(DateTime(timezone=True), server_default=text("now()"),nullable=False)
    __table_args__ = (UniqueConstraint("task_id", "user_id", name="uq_task_user"),)
    task=relationship("GroupTask",back_populates="assignments")
    user=relationship("Users")

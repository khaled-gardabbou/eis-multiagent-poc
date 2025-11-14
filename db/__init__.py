from sqlalchemy import create_engine, Column, Integer, String, Date, DateTime, Text, ForeignKey
from sqlalchemy.orm import sessionmaker, declarative_base, relationship
from datetime import datetime
from dotenv import load_dotenv
import os
# Base declarative
Base = declarative_base()
load_dotenv()
# Création de la base SQLite
DATABASE_URL = os.getenv("DATABASE_PATH")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(bind=engine)
session = SessionLocal()

# Models

class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, autoincrement=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    department = Column(String(100))
    role = Column(String(100))
    created_at = Column(DateTime, default=datetime.utcnow)

    absences = relationship("Absence", back_populates="employee", cascade="all, delete-orphan")
    leave_requests = relationship("LeaveRequest", back_populates="employee", cascade="all, delete-orphan")

class Absence(Base):
    __tablename__ = "absences"

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    date = Column(Date, nullable=False)
    reason = Column(String(200))
    note = Column(Text)

    employee = relationship("Employee", back_populates="absences")

class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    type = Column(String(50), nullable=False)  # ex: vacation, sick, unpaid
    status = Column(String(20), default="pending", nullable=False)
    note = Column(Text)

    employee = relationship("Employee", back_populates="leave_requests")

# Crée les tables si elles n'existent pas
Base.metadata.create_all(bind=engine)

def close_session():
    '''Ferme la session SQLAlchemy proprement'''
    session.close()
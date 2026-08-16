
from werkzeug.security import generate_password_hash
import mysql.connector, os
from dotenv import load_dotenv
load_dotenv()

cfg=dict(host=os.getenv("DB_HOST","127.0.0.1"),port=int(os.getenv("DB_PORT","3306")),
         user=os.getenv("DB_USER","root"),password=os.getenv("DB_PASSWORD",""),database=os.getenv("DB_NAME","smartgeoattend"))
cn=mysql.connector.connect(**cfg); cur=cn.cursor()

users=[
("ADM001","Admin User","admin@college.local","admin123","Admin","Administration",None),
("ADM002","Meena Admin","meena.admin@college.local","demo123","Admin","Administration",None),
("STF001","Demo Staff","staff@college.local","staff123","Staff","CSE",None),
("STF002","Karthik Staff","karthik.staff@college.local","demo123","Staff","CSE",None),
("STF003","Divya Staff","divya.staff@college.local","demo123","Staff","ECE",None),
("STF004","Rahul Staff","rahul.staff@college.local","demo123","Staff","AI&DS",None),
("STU001","Demo Student","student@college.local","student123","Student","CSE","22CSE001"),
("STU002","Priya Student","priya@college.local","student123","Student","CSE","22CSE002"),
("STU003","Arun Student","arun@college.local","student123","Student","ECE","22ECE014"),
("STU004","Nisha Student","nisha@college.local","demo123","Student","AI&DS","22AIDS031"),
("STU005","Vikram Student","vikram@college.local","demo123","Student","CSE","22CSE045"),
("STU006","Keerthi Student","keerthi@college.local","demo123","Student","ECE","22ECE052"),
("STU007","Sanjay Student","sanjay@college.local","demo123","Student","CSE","22CSE061"),
("STU008","Harini Student","harini@college.local","demo123","Student","AI&DS","22AIDS067"),
("STU009","Dinesh Student","dinesh@college.local","demo123","Student","CSE","22CSE072"),
("STU010","Lavanya Student","lavanya@college.local","demo123","Student","ECE","22ECE081"),
("STU011","Manoj Student","manoj@college.local","demo123","Student","CSE","22CSE093"),
]

for row in users:
    cur.execute("""INSERT INTO users(id,name,email,password_hash,role,department,register_no)
                   VALUES(%s,%s,%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE name=VALUES(name),password_hash=VALUES(password_hash),
                   role=VALUES(role),department=VALUES(department),register_no=VALUES(register_no),is_active=1""",
                (row[0],row[1],row[2],generate_password_hash(row[3]),row[4],row[5],row[6]))

courses=[
("CRS001","CS101","Full Stack Web Development","Web Development","Build modern full-stack applications with React, REST APIs and MySQL.","HTML & CSS\nJavaScript\nReact\nREST APIs\nMySQL\nDeployment","Mon & Wed · 10:00 AM", "STF001",60,4.8),
("CRS002","AI201","Applied Artificial Intelligence","Artificial Intelligence","Practical AI foundations, model evaluation and responsible AI application design.","Python for AI\nData preprocessing\nML fundamentals\nComputer Vision\nAI evaluation\nResponsible AI","Tue & Thu · 2:00 PM", "STF001",50,4.9),
("CRS003","DB301","Database Systems","Computer Science","Design reliable relational databases and production-ready SQL workflows.","ER modeling\nNormalization\nSQL\nIndexes\nTransactions\nSecurity","Friday · 11:00 AM", "STF001",55,4.7),
("CRS004","DS210","Data Structures & Algorithms","Computer Science","Master core data structures and algorithmic problem solving.","Arrays & Strings\nTrees\nGraphs\nSorting\nSearching\nComplexity","Mon & Fri · 3:00 PM", "STF001",70,4.6),
]
for c in courses:
    cur.execute("""INSERT INTO courses(id,code,title,category,description,syllabus,schedule,teacher_id,seats,rating)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE title=VALUES(title),description=VALUES(description),
                   syllabus=VALUES(syllabus),schedule=VALUES(schedule),teacher_id=VALUES(teacher_id),
                   seats=VALUES(seats),rating=VALUES(rating),is_published=1""",c)

assignments=[
("ASG001","CRS001","Build a REST API","Create a CRUD API for a small academic module. Include validation and error handling.","2026-08-25 23:59:00",100),
("ASG002","CRS002","AI Model Evaluation","Explain precision, recall and why accuracy can be misleading on imbalanced data.","2026-08-27 23:59:00",100),
("ASG003","CRS003","Normalize a College Schema","Normalize a sample college database to 3NF and justify each decomposition.","2026-08-29 23:59:00",100),
]
for a in assignments:
    cur.execute("""INSERT INTO assignments(id,course_id,title,description,due_date,max_score)
                   VALUES(%s,%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE title=VALUES(title),description=VALUES(description),
                   due_date=VALUES(due_date),max_score=VALUES(max_score)""",a)

exams=[
("EXM001","CRS001","Web Development Midterm","2026-09-05 10:00:00",100),
("EXM002","CRS002","AI Fundamentals Quiz","2026-09-07 14:00:00",100),
("EXM003","CRS003","Database Systems Exam","2026-09-09 11:00:00",100),
]
for e in exams:
    cur.execute("""INSERT INTO exams(id,course_id,title,exam_date,max_marks)
                   VALUES(%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE title=VALUES(title),exam_date=VALUES(exam_date),max_marks=VALUES(max_marks)""",e)

# Demo enrollments and grades
for eid,cid,sid in [("ENR001","CRS001","STU001"),("ENR002","CRS002","STU001"),("ENR003","CRS003","STU001"),
                    ("ENR004","CRS001","STU002"),("ENR005","CRS002","STU002")]:
    cur.execute("""INSERT INTO enrollments(id,course_id,student_id,status)
                   VALUES(%s,%s,%s,'active') ON DUPLICATE KEY UPDATE status='active'""",(eid,cid,sid))

for gid,exid,sid,marks,fb in [
    ("GRD001","EXM001","STU001",78,"Good implementation. Improve API error handling."),
    ("GRD002","EXM002","STU001",68,"Strong fundamentals. Revise evaluation metrics."),
    ("GRD003","EXM003","STU001",54,"Review normalization and transaction concepts."),
    ("GRD004","EXM001","STU002",88,"Excellent work and clear reasoning."),
]:
    cur.execute("""INSERT INTO grades(id,exam_id,student_id,marks,max_marks,feedback)
                   VALUES(%s,%s,%s,%s,100,%s)
                   ON DUPLICATE KEY UPDATE marks=VALUES(marks),feedback=VALUES(feedback)""",
                (gid,exid,sid,marks,fb))

# Demo pending registration requests for the Admin/Staff notification workflow
requests=[
("REQDEMO001","Aishwarya New Student","aishwarya.request@college.local","demo123","Student","CSE","26CSE101"),
("REQDEMO002","Bala New Student","bala.request@college.local","demo123","Student","ECE","26ECE102"),
("REQDEMO003","New Staff Candidate","newstaff.request@college.local","demo123","Staff","AI&DS",None),
]
for rid,name,email,pw,role,dept,reg in requests:
    cur.execute("""INSERT INTO registration_requests(id,name,email,password_hash,requested_role,department,register_no,status)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,'Pending')
                   ON DUPLICATE KEY UPDATE status='Pending',name=VALUES(name),email=VALUES(email),password_hash=VALUES(password_hash),requested_role=VALUES(requested_role),department=VALUES(department),register_no=VALUES(register_no)""",
                (rid,name,email,generate_password_hash(pw),role,dept,reg))

cn.commit(); cur.close(); cn.close()
print("Education Management demo data seeded successfully.")

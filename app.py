
from flask import Flask, request, jsonify, session, Response
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from dotenv import load_dotenv
import os, math, csv, io, uuid
from functools import wraps

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-in-production")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
CORS(app, supports_credentials=True, origins=[
    os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"),
    "http://localhost:5174", "http://localhost:5175"
])

DB = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "smartgeoattend"),
}

def conn(with_db=True):
    cfg = DB.copy()
    if not with_db:
        cfg.pop("database", None)
    return mysql.connector.connect(**cfg)

def q(sql, params=(), fetch=False, many=False, db=True):
    c = conn(db); cur = c.cursor(dictionary=True)
    try:
        cur.executemany(sql, params) if many else cur.execute(sql, params)
        if fetch:
            return cur.fetchall()
        c.commit()
        return cur.lastrowid
    finally:
        cur.close(); c.close()

def one(sql, params=()):
    rows = q(sql, params, True)
    return rows[0] if rows else None

def user_out(u):
    if not u: return None
    return {
        "id": u["id"], "name": u["name"], "email": u["email"],
        "role": u["role"], "department": u.get("department"),
        "registerNo": u.get("register_no")
    }

def current_user():
    uid = session.get("user_id")
    return one("SELECT * FROM users WHERE id=%s AND is_active=1", (uid,)) if uid else None

def require_role(*roles):
    u = current_user()
    if not u: return None, (jsonify(error="Authentication required"), 401)
    if u["role"] not in roles: return None, (jsonify(error="Access denied"), 403)
    return u, None

def request_out(r):
    return {
        "id": r["id"], "name": r["name"], "email": r["email"],
        "role": r["requested_role"], "department": r.get("department"),
        "registerNo": r.get("register_no"), "status": r["status"],
        "createdAt": r["created_at"].isoformat() if r.get("created_at") else None,
        "reviewedAt": r["reviewed_at"].isoformat() if r.get("reviewed_at") else None,
        "reviewerName": r.get("reviewer_name")
    }

def distance_m(lat1, lon1, lat2, lon2):
    R, p = 6371000, math.pi / 180
    a = math.sin((lat2-lat1)*p/2)**2 + math.cos(lat1*p)*math.cos(lat2*p)*math.sin((lon2-lon1)*p/2)**2
    return 2 * R * math.asin(math.sqrt(a))

def safe_int(v, default=0):
    try: return int(v)
    except: return default

def safe_float(v, default=0):
    try: return float(v)
    except: return default

def serialize_course(r):
    return {
        "id": r["id"], "title": r["title"], "code": r["code"],
        "category": r["category"], "description": r["description"],
        "syllabus": r["syllabus"], "schedule": r["schedule"],
        "teacherId": r["teacher_id"], "teacherName": r.get("teacher_name"),
        "seats": r["seats"], "enrolled": r.get("enrolled", 0),
        "rating": float(r["rating"]), "isPublished": bool(r["is_published"])
    }

def attendance_rows_for(u):
    sql = """SELECT a.*, u.name user_name,u.role,u.register_no
             FROM attendance a JOIN users u ON u.id=a.user_id"""
    params = []
    if u["role"] == "Student":
        sql += " WHERE a.user_id=%s"; params = [u["id"]]
    sql += " ORDER BY a.punch_in DESC"
    rows = q(sql, params, True)
    return [{
        "id": r["id"], "userId": r["user_id"], "userName": r["user_name"],
        "role": r["role"], "registerNo": r["register_no"] or "-",
        "loginTime": r["punch_in"].isoformat(),
        "logoutTime": r["punch_out"].isoformat() if r["punch_out"] else None,
        "loginLocation": {"latitude": float(r["in_latitude"]), "longitude": float(r["in_longitude"]),
                          "accuracy": float(r["in_accuracy"] or 0), "distance": float(r["in_distance_m"]), "inside": True},
        "logoutLocation": ({"latitude": float(r["out_latitude"]), "longitude": float(r["out_longitude"]),
                            "accuracy": float(r["out_accuracy"] or 0), "distance": float(r["out_distance_m"]), "inside": True}
                           if r["out_latitude"] is not None else None)
    } for r in rows]

def percentage(n, d):
    return round((n / d) * 100, 1) if d else 0

@app.get("/api/health")
def health():
    try:
        c = conn(); c.close()
        return jsonify(ok=True, database=True)
    except Exception as e:
        return jsonify(ok=False, database=False, error=str(e)), 503

@app.post("/api/register")
def register_request():
    d = request.get_json() or {}
    name = (d.get("name") or "").strip()
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""
    role = d.get("role") or ""
    department = (d.get("department") or "CSE").strip()
    register_no = (d.get("registerNo") or "").strip() or None
    if role not in ("Staff", "Student"):
        return jsonify(error="Only Staff or Student accounts can request access."), 400
    if not name or not email or len(password) < 6:
        return jsonify(error="Name, email and password (6+ chars) are required."), 400
    if one("SELECT id FROM users WHERE LOWER(email)=LOWER(%s)", (email,)):
        return jsonify(error="An account with this email already exists."), 409
    if register_no and role == "Student" and one("SELECT id FROM users WHERE register_no=%s", (register_no,)):
        return jsonify(error="This register number is already registered."), 409
    pending = one("SELECT id FROM registration_requests WHERE LOWER(email)=LOWER(%s) AND status='Pending'", (email,))
    if pending:
        return jsonify(error="A request for this email is already pending approval."), 409
    rid = "REQ" + uuid.uuid4().hex[:10].upper()
    q("""INSERT INTO registration_requests
         (id,name,email,password_hash,requested_role,department,register_no,status)
         VALUES(%s,%s,%s,%s,%s,%s,%s,'Pending')""",
      (rid,name,email,generate_password_hash(password),role,department,register_no if role=="Student" else None))
    return jsonify(ok=True,message="Registration request submitted. Wait for Admin/Staff approval before signing in.",requestId=rid), 201

@app.get("/api/registration-requests")
def registration_requests():
    u, err = require_role("Admin", "Staff")
    if err: return err
    sql = """SELECT r.*, rv.name reviewer_name FROM registration_requests r
             LEFT JOIN users rv ON rv.id=r.reviewed_by
             WHERE r.status='Pending'"""
    params = []
    if u["role"] == "Staff":
        sql += " AND r.requested_role='Student'"
    sql += " ORDER BY r.created_at DESC"
    rows = q(sql, params, True)
    return jsonify(requests=[request_out(r) for r in rows], count=len(rows))

@app.get("/api/notifications")
def notifications():
    u, err = require_role("Admin", "Staff")
    if err: return err
    if u["role"] == "Admin":
        r = one("SELECT COUNT(*) n FROM registration_requests WHERE status='Pending'")
        items = q("""SELECT id,name,requested_role,created_at FROM registration_requests
                    WHERE status='Pending' ORDER BY created_at DESC LIMIT 10""", fetch=True)
    else:
        r = one("SELECT COUNT(*) n FROM registration_requests WHERE status='Pending' AND requested_role='Student'")
        items = q("""SELECT id,name,requested_role,created_at FROM registration_requests
                    WHERE status='Pending' AND requested_role='Student'
                    ORDER BY created_at DESC LIMIT 10""", fetch=True)
    return jsonify(count=r["n"], items=[{"id":x["id"],"name":x["name"],"role":x["requested_role"],"createdAt":x["created_at"].isoformat()} for x in items])

@app.post("/api/registration-requests/<rid>/approve")
def approve_registration(rid):
    u, err = require_role("Admin", "Staff")
    if err: return err
    r = one("SELECT * FROM registration_requests WHERE id=%s AND status='Pending'", (rid,))
    if not r: return jsonify(error="Pending request not found."), 404
    if u["role"] == "Staff" and r["requested_role"] != "Student":
        return jsonify(error="Staff can approve Student requests only."), 403
    if one("SELECT id FROM users WHERE LOWER(email)=LOWER(%s)", (r["email"],)):
        q("UPDATE registration_requests SET status='Rejected',reviewed_by=%s,reviewed_at=NOW(),rejection_reason=%s WHERE id=%s", (u["id"],"An account with this email already exists.",rid))
        return jsonify(error="An account with this email already exists."), 409
    prefix = "STF" if r["requested_role"] == "Staff" else "STU"
    uid = prefix + uuid.uuid4().hex[:8].upper()
    q("""INSERT INTO users(id,name,email,password_hash,role,department,register_no,is_active)
         VALUES(%s,%s,%s,%s,%s,%s,%s,1)""",
      (uid,r["name"],r["email"],r["password_hash"],r["requested_role"],r["department"],r["register_no"]))
    q("UPDATE registration_requests SET status='Approved',reviewed_by=%s,reviewed_at=NOW() WHERE id=%s", (u["id"],rid))
    return jsonify(ok=True,message=f"{r['requested_role']} request approved.",user=user_out(one("SELECT * FROM users WHERE id=%s",(uid,))))

@app.post("/api/registration-requests/<rid>/reject")
def reject_registration(rid):
    u, err = require_role("Admin", "Staff")
    if err: return err
    r = one("SELECT * FROM registration_requests WHERE id=%s AND status='Pending'", (rid,))
    if not r: return jsonify(error="Pending request not found."), 404
    if u["role"] == "Staff" and r["requested_role"] != "Student":
        return jsonify(error="Staff can reject Student requests only."), 403
    d = request.get_json() or {}
    reason = (d.get("reason") or "Rejected by reviewer").strip()[:500]
    q("UPDATE registration_requests SET status='Rejected',reviewed_by=%s,reviewed_at=NOW(),rejection_reason=%s WHERE id=%s", (u["id"],reason,rid))
    return jsonify(ok=True,message=f"{r['requested_role']} request rejected.")

@app.post("/api/login")
def login():
    d = request.get_json() or {}
    email, password, role = (d.get("email") or "").strip().lower(), d.get("password") or "", d.get("role") or ""
    u = one("SELECT * FROM users WHERE LOWER(email)=LOWER(%s) AND is_active=1", (email,))
    if not u or not check_password_hash(u["password_hash"], password):
        return jsonify(error="Invalid email or password."), 401
    if u["role"] != role:
        return jsonify(error=f"Access denied. This account is registered as {u['role']}."), 403
    session["user_id"] = u["id"]
    return jsonify(user=user_out(u))

@app.post("/api/logout")
def logout():
    session.clear(); return jsonify(ok=True)

@app.get("/api/me")
def me():
    u = current_user()
    return jsonify(user=user_out(u) if u else None)

@app.get("/api/campus")
def campus():
    r = one("SELECT id,name,latitude,longitude,radius_meters FROM campus_settings WHERE id=1")
    if not r: return jsonify(error="Campus settings not configured"), 500
    r["radiusMeters"] = float(r.pop("radius_meters"))
    r["latitude"], r["longitude"] = float(r["latitude"]), float(r["longitude"])
    return jsonify(campus=r)

@app.put("/api/campus")
def update_campus():
    u, err = require_role("Admin")
    if err: return err
    d = request.get_json() or {}
    lat, lon, radius = safe_float(d.get("latitude"), 999), safe_float(d.get("longitude"), 999), safe_float(d.get("radiusMeters"))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and radius >= 10):
        return jsonify(error="Invalid geofence values."), 400
    q("UPDATE campus_settings SET name=%s,latitude=%s,longitude=%s,radius_meters=%s WHERE id=1",
      (d.get("name") or "College Campus", lat, lon, radius))
    return jsonify(ok=True)

@app.get("/api/users")
def users():
    u, err = require_role("Admin")
    if err: return err
    rows = q("SELECT id,name,email,role,department,register_no,is_active,created_at FROM users ORDER BY role,name", fetch=True)
    return jsonify(users=[user_out(x) | {"isActive": bool(x["is_active"])} for x in rows])

@app.post("/api/users")
def create_user():
    u, err = require_role("Admin")
    if err: return err
    d = request.get_json() or {}; role = d.get("role")
    if role not in ("Admin", "Staff", "Student"):
        return jsonify(error="Invalid role."), 400
    email, password = (d.get("email") or "").strip().lower(), d.get("password") or ""
    if not d.get("name") or not email or len(password) < 6:
        return jsonify(error="Name, email and password (6+ chars) are required."), 400
    if one("SELECT id FROM users WHERE LOWER(email)=LOWER(%s)", (email,)):
        return jsonify(error="Email already exists."), 409
    prefix = {"Admin":"ADM","Staff":"STF","Student":"STU"}[role]
    uid = prefix + uuid.uuid4().hex[:8].upper()
    q("""INSERT INTO users(id,name,email,password_hash,role,department,register_no)
         VALUES(%s,%s,%s,%s,%s,%s,%s)""",
      (uid,d["name"],email,generate_password_hash(password),role,d.get("department","CSE"),
       d.get("registerNo") if role=="Student" else None))
    return jsonify(user=user_out(one("SELECT * FROM users WHERE id=%s",(uid,)))), 201

@app.delete("/api/users/<uid>")
def delete_user(uid):
    u, err = require_role("Admin")
    if err: return err
    if uid == u["id"]: return jsonify(error="You cannot deactivate your own admin account."), 400
    q("UPDATE users SET is_active=0 WHERE id=%s", (uid,))
    return jsonify(ok=True)

@app.get("/api/courses")
def courses():
    search = (request.args.get("search") or "").strip()
    category = (request.args.get("category") or "").strip()
    sql = """SELECT c.*, t.name teacher_name, COUNT(e.id) enrolled
             FROM courses c LEFT JOIN users t ON t.id=c.teacher_id
             LEFT JOIN enrollments e ON e.course_id=c.id AND e.status='active'
             WHERE c.is_published=1"""
    params=[]
    if search:
        sql += " AND (c.title LIKE %s OR c.code LIKE %s OR c.category LIKE %s)"
        s=f"%{search}%"; params += [s,s,s]
    if category:
        sql += " AND c.category=%s"; params.append(category)
    sql += " GROUP BY c.id ORDER BY c.rating DESC,c.title"
    rows=q(sql,params,True)
    return jsonify(courses=[serialize_course(r) for r in rows])

@app.get("/api/courses/<cid>")
def course_detail(cid):
    r=one("""SELECT c.*,t.name teacher_name,COUNT(e.id) enrolled
             FROM courses c LEFT JOIN users t ON t.id=c.teacher_id
             LEFT JOIN enrollments e ON e.course_id=c.id AND e.status='active'
             WHERE c.id=%s GROUP BY c.id""",(cid,))
    if not r: return jsonify(error="Course not found."),404
    return jsonify(course=serialize_course(r))

@app.post("/api/courses/<cid>/enroll")
def enroll(cid):
    u,err=require_role("Student")
    if err:return err
    c=one("SELECT * FROM courses WHERE id=%s AND is_published=1",(cid,))
    if not c:return jsonify(error="Course not found."),404
    existing=one("SELECT id,status FROM enrollments WHERE course_id=%s AND student_id=%s",(cid,u["id"]))
    if existing and existing["status"]=="active":return jsonify(error="Already enrolled."),409
    count=one("SELECT COUNT(*) n FROM enrollments WHERE course_id=%s AND status='active'",(cid,))["n"]
    if count>=c["seats"]:return jsonify(error="Course is full."),409
    if existing:q("UPDATE enrollments SET status='active',enrolled_at=NOW() WHERE id=%s",(existing["id"],))
    else:q("INSERT INTO enrollments(id,course_id,student_id) VALUES(%s,%s,%s)",("ENR"+uuid.uuid4().hex[:10],cid,u["id"]))
    return jsonify(ok=True,message="Course enrolled successfully.")

@app.get("/api/my/courses")
def my_courses():
    u,err=require_role("Student","Staff","Admin")
    if err:return err
    if u["role"]!="Student": return jsonify(courses=[])
    rows=q("""SELECT c.*,t.name teacher_name,COUNT(e2.id) enrolled,en.status enrollment_status
              FROM enrollments en JOIN courses c ON c.id=en.course_id
              LEFT JOIN users t ON t.id=c.teacher_id
              LEFT JOIN enrollments e2 ON e2.course_id=c.id AND e2.status='active'
              WHERE en.student_id=%s AND en.status='active' GROUP BY c.id,en.status
              ORDER BY c.title""",(u["id"],),True)
    out=[serialize_course(r)|{"enrollmentStatus":r["enrollment_status"]} for r in rows]
    return jsonify(courses=out)

@app.get("/api/assignments")
def assignments():
    u,err=require_role("Admin","Staff","Student")
    if err:return err
    course_filter=request.args.get("courseId")
    sql="""SELECT a.*,c.title course_title,
           (SELECT COUNT(*) FROM assignment_submissions s WHERE s.assignment_id=a.id) submissions
           FROM assignments a JOIN courses c ON c.id=a.course_id WHERE 1=1"""
    params=[]
    if u["role"]=="Student":
        sql+=" AND a.course_id IN (SELECT course_id FROM enrollments WHERE student_id=%s AND status='active')";params.append(u["id"])
    if course_filter:sql+=" AND a.course_id=%s";params.append(course_filter)
    sql+=" ORDER BY a.due_date ASC"
    rows=q(sql,params,True)
    out=[]
    for r in rows:
        sub=one("SELECT id,submitted_at,score,feedback FROM assignment_submissions WHERE assignment_id=%s AND student_id=%s",(r["id"],u["id"])) if u["role"]=="Student" else None
        out.append({"id":r["id"],"courseId":r["course_id"],"courseTitle":r["course_title"],"title":r["title"],
                    "description":r["description"],"dueDate":r["due_date"].isoformat(),"maxScore":r["max_score"],
                    "submissions":r["submissions"],"submission":({"id":sub["id"],"submittedAt":sub["submitted_at"].isoformat(),
                    "score":sub["score"],"feedback":sub["feedback"]} if sub else None)})
    return jsonify(assignments=out)

@app.post("/api/assignments/<aid>/submit")
def submit_assignment(aid):
    u,err=require_role("Student")
    if err:return err
    a=one("SELECT * FROM assignments WHERE id=%s",(aid,))
    if not a:return jsonify(error="Assignment not found."),404
    enrolled=one("SELECT id FROM enrollments WHERE course_id=%s AND student_id=%s AND status='active'",(a["course_id"],u["id"]))
    if not enrolled:return jsonify(error="You must be enrolled in this course before submitting."),403
    d=request.get_json() or {}
    text=(d.get("answer") or "").strip()
    if len(text)<3:return jsonify(error="Please provide an answer before submitting."),400
    existing=one("SELECT id FROM assignment_submissions WHERE assignment_id=%s AND student_id=%s",(aid,u["id"]))
    if existing:q("UPDATE assignment_submissions SET answer=%s,submitted_at=NOW() WHERE id=%s",(text,existing["id"]))
    else:q("INSERT INTO assignment_submissions(id,assignment_id,student_id,answer) VALUES(%s,%s,%s,%s)",
          ("SUB"+uuid.uuid4().hex[:10],aid,u["id"],text))
    return jsonify(ok=True,message="Assignment submitted. AI feedback will appear after teacher evaluation.")

@app.get("/api/exams")
def exams():
    u,err=require_role("Admin","Staff","Student")
    if err:return err
    sql="""SELECT ex.*,c.title course_title,
           (SELECT COUNT(*) FROM grades g WHERE g.exam_id=ex.id) graded
           FROM exams ex JOIN courses c ON c.id=ex.course_id WHERE 1=1"""
    params=[]
    if u["role"]=="Student":
        sql+=" AND ex.course_id IN (SELECT course_id FROM enrollments WHERE student_id=%s AND status='active')";params=[u["id"]]
    sql+=" ORDER BY ex.exam_date"
    rows=q(sql,params,True)
    return jsonify(exams=[{"id":r["id"],"courseId":r["course_id"],"courseTitle":r["course_title"],"title":r["title"],
                           "examDate":r["exam_date"].isoformat(),"maxMarks":r["max_marks"],"graded":r["graded"]} for r in rows])

@app.get("/api/grades")
def grades():
    u,err=require_role("Admin","Staff","Student")
    if err:return err
    sql="""SELECT g.*,ex.title exam_title,c.title course_title
           FROM grades g JOIN exams ex ON ex.id=g.exam_id JOIN courses c ON c.id=ex.course_id
           WHERE 1=1"""
    params=[]
    if u["role"]=="Student":sql+=" AND g.student_id=%s";params=[u["id"]]
    sql+=" ORDER BY ex.exam_date DESC"
    rows=q(sql,params,True)
    return jsonify(grades=[{"id":r["id"],"examId":r["exam_id"],"examTitle":r["exam_title"],"courseTitle":r["course_title"],
                           "studentId":r["student_id"],"marks":r["marks"],"maxMarks":r["max_marks"],
                           "percentage":percentage(r["marks"],r["max_marks"]),"feedback":r["feedback"]} for r in rows])

@app.get("/api/analytics")
def analytics():
    u,err=require_role("Admin","Staff","Student")
    if err:return err
    target_id=u["id"] if u["role"]=="Student" else request.args.get("studentId")
    if u["role"]!="Student" and not target_id:
        return jsonify(error="studentId is required for staff/admin analytics."),400
    stu=one("SELECT id,name,department,register_no FROM users WHERE id=%s AND role='Student'",(target_id,))
    if not stu:return jsonify(error="Student not found."),404
    att=q("""SELECT COUNT(*) total, SUM(punch_out IS NOT NULL) completed,
             COUNT(DISTINCT DATE(punch_in)) days FROM attendance WHERE user_id=%s""",(target_id,),True)[0]
    total_classes=one("""SELECT COUNT(*) n FROM attendance WHERE user_id=%s""",(target_id,))["n"]
    grades_rows=q("""SELECT g.marks,g.max_marks,c.title FROM grades g
                     JOIN exams e ON e.id=g.exam_id JOIN courses c ON c.id=e.course_id
                     WHERE g.student_id=%s""",(target_id,),True)
    avg_grade=round(sum((r["marks"]/r["max_marks"]*100) for r in grades_rows)/len(grades_rows),1) if grades_rows else 0
    enrolled=one("SELECT COUNT(*) n FROM enrollments WHERE student_id=%s AND status='active'",(target_id,))["n"]
    attendance_rate=percentage(att["completed"],total_classes)
    risk=max(0,min(100,round((70-attendance_rate)*0.9 + max(0,60-avg_grade)*0.8)))
    if attendance_rate<65 or avg_grade<50:risk=max(risk,75)
    elif attendance_rate<75 or avg_grade<60:risk=max(risk,45)
    recommendations=[]
    if attendance_rate<75:recommendations.append("Improve attendance: maintain consistent campus check-in and check-out.")
    if avg_grade<60:recommendations.append("Prioritize weak subjects and schedule two focused revision blocks each week.")
    if enrolled==0:recommendations.append("Enroll in your required courses to unlock assignments and academic tracking.")
    if not recommendations:recommendations.append("Performance is stable. Continue the current study and attendance routine.")
    return jsonify(student={"id":stu["id"],"name":stu["name"],"department":stu["department"],"registerNo":stu["register_no"]},
                   metrics={"attendanceRate":attendance_rate,"averageGrade":avg_grade,"riskScore":risk,"enrolledCourses":enrolled,"attendanceDays":att["days"] or 0},
                   recommendations=recommendations,
                   engine={"name":"Academic Insight Engine","version":"1.0","method":"attendance + grade trend rules"})

@app.get("/api/reports/summary")
def report_summary():
    u,err=require_role("Admin","Staff")
    if err:return err
    students=one("SELECT COUNT(*) n FROM users WHERE role='Student' AND is_active=1")["n"]
    staff=one("SELECT COUNT(*) n FROM users WHERE role='Staff' AND is_active=1")["n"]
    courses=one("SELECT COUNT(*) n FROM courses WHERE is_published=1")["n"]
    today=one("SELECT COUNT(DISTINCT user_id) n FROM attendance WHERE DATE(punch_in)=CURDATE()")["n"]
    active=one("SELECT COUNT(*) n FROM attendance WHERE punch_out IS NULL")["n"]
    avg=one("""SELECT AVG(x.pct) avg_pct FROM
               (SELECT a.user_id, COUNT(a.id) total, SUM(a.punch_out IS NOT NULL) done,
                (SUM(a.punch_out IS NOT NULL)/COUNT(a.id))*100 pct
                FROM attendance a GROUP BY a.user_id) x""")["avg_pct"] or 0
    return jsonify(summary={"students":students,"staff":staff,"courses":courses,"presentToday":today,
                            "activeSessions":active,"averageAttendance":round(float(avg),1)})

@app.get("/api/reports/attendance.csv")
def report_csv():
    u,err=require_role("Admin")
    if err:return err
    rows=q("""SELECT u.name,u.email,u.role,u.department,u.register_no,a.punch_in,a.punch_out,
              a.in_distance_m,a.out_distance_m FROM attendance a JOIN users u ON u.id=a.user_id
              ORDER BY a.punch_in DESC""",fetch=True)
    s=io.StringIO();w=csv.writer(s)
    w.writerow(["Name","Email","Role","Department","Register No","Punch In","Punch Out","In Distance (m)","Out Distance (m)"])
    for r in rows:w.writerow([r["name"],r["email"],r["role"],r["department"],r["register_no"] or "",
                              r["punch_in"],r["punch_out"] or "",r["in_distance_m"],r["out_distance_m"] or ""])
    return Response(s.getvalue(),mimetype="text/csv",
                    headers={"Content-Disposition":"attachment; filename=attendance_report.csv"})


@app.post("/api/courses")
def create_course():
    u,err=require_role("Admin","Staff")
    if err:return err
    d=request.get_json() or {}
    if not d.get("title") or not d.get("code"):
        return jsonify(error="Course title and code are required."),400
    cid="CRS"+uuid.uuid4().hex[:10].upper()
    teacher_id=u["id"] if u["role"]=="Staff" else d.get("teacherId")
    if u["role"]=="Admin" and teacher_id:
        teacher=one("SELECT id FROM users WHERE id=%s AND role='Staff' AND is_active=1",(teacher_id,))
        if not teacher:return jsonify(error="Selected teacher is not an active staff account."),400
    if safe_int(d.get("seats"),60) < 1:return jsonify(error="Seats must be at least 1."),400
    q("""INSERT INTO courses(id,code,title,category,description,syllabus,schedule,teacher_id,seats,rating)
         VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
      (cid,d["code"],d["title"],d.get("category","General"),d.get("description",""),
       d.get("syllabus",""),d.get("schedule","TBA"),teacher_id,safe_int(d.get("seats"),60),safe_float(d.get("rating"),4.5)))
    return jsonify(ok=True,courseId=cid),201

@app.post("/api/assignments")
def create_assignment():
    u,err=require_role("Admin","Staff")
    if err:return err
    d=request.get_json() or {}
    if not d.get("courseId") or not d.get("title") or not d.get("dueDate"):
        return jsonify(error="Course, title and due date are required."),400
    if u["role"]=="Staff":
        allowed=one("SELECT id FROM courses WHERE id=%s AND teacher_id=%s",(d["courseId"],u["id"]))
        if not allowed:return jsonify(error="You can only manage assignments for your courses."),403
    aid="ASG"+uuid.uuid4().hex[:10].upper()
    q("""INSERT INTO assignments(id,course_id,title,description,due_date,max_score)
         VALUES(%s,%s,%s,%s,%s,%s)""",
      (aid,d["courseId"],d["title"],d.get("description",""),d["dueDate"],safe_int(d.get("maxScore"),100)))
    return jsonify(ok=True,assignmentId=aid),201

@app.post("/api/exams")
def create_exam():
    u,err=require_role("Admin","Staff")
    if err:return err
    d=request.get_json() or {}
    if not d.get("courseId") or not d.get("title") or not d.get("examDate"):
        return jsonify(error="Course, title and exam date are required."),400
    if u["role"]=="Staff":
        allowed=one("SELECT id FROM courses WHERE id=%s AND teacher_id=%s",(d["courseId"],u["id"]))
        if not allowed:return jsonify(error="You can only manage exams for your courses."),403
    eid="EXM"+uuid.uuid4().hex[:10].upper()
    q("INSERT INTO exams(id,course_id,title,exam_date,max_marks) VALUES(%s,%s,%s,%s,%s)",
      (eid,d["courseId"],d["title"],d["examDate"],safe_int(d.get("maxMarks"),100)))
    return jsonify(ok=True,examId=eid),201

@app.post("/api/grades")
def upsert_grade():
    u,err=require_role("Admin","Staff")
    if err:return err
    d=request.get_json() or {}
    exam=one("SELECT * FROM exams WHERE id=%s",(d.get("examId"),))
    if not exam:return jsonify(error="Exam not found."),404
    if u["role"]=="Staff":
        allowed=one("SELECT id FROM courses WHERE id=%s AND teacher_id=%s",(exam["course_id"],u["id"]))
        if not allowed:return jsonify(error="You can only enter grades for your courses."),403
    marks=safe_float(d.get("marks"),-1)
    if marks<0 or marks>exam["max_marks"]:return jsonify(error="Marks are outside the allowed range."),400
    gid=one("SELECT id FROM grades WHERE exam_id=%s AND student_id=%s",(exam["id"],d.get("studentId")))
    if gid:q("UPDATE grades SET marks=%s,feedback=%s,max_marks=%s WHERE id=%s",(marks,d.get("feedback",""),exam["max_marks"],gid["id"]))
    else:q("INSERT INTO grades(id,exam_id,student_id,marks,max_marks,feedback) VALUES(%s,%s,%s,%s,%s,%s)",
           ("GRD"+uuid.uuid4().hex[:10],exam["id"],d.get("studentId"),marks,exam["max_marks"],d.get("feedback","")))
    return jsonify(ok=True,message="Grade saved successfully.")

def verify_geo(d):
    try: lat=float(d["latitude"]);lon=float(d["longitude"]);acc=float(d.get("accuracy",9999))
    except: return None,"Valid GPS coordinates are required."
    c=one("SELECT * FROM campus_settings WHERE id=1")
    dist=distance_m(lat,lon,float(c["latitude"]),float(c["longitude"]))
    if acc>100:return None,f"GPS accuracy is too low (±{round(acc)} m)."
    if dist>float(c["radius_meters"]):return None,f"You are outside the campus geofence ({round(dist)} m away)."
    return {"lat":lat,"lon":lon,"acc":acc,"dist":dist},None

@app.post("/api/attendance/punch-in")
def punch_in():
    u,err=require_role("Staff","Student")
    if err:return err
    geo,msg=verify_geo(request.get_json() or {})
    if msg:return jsonify(error=msg),403
    if one("SELECT id FROM attendance WHERE user_id=%s AND punch_out IS NULL",(u["id"],)):
        return jsonify(error="You already have an active attendance session."),409
    aid="ATT"+uuid.uuid4().hex[:10].upper()
    q("""INSERT INTO attendance(id,user_id,punch_in,in_latitude,in_longitude,in_accuracy,in_distance_m)
         VALUES(%s,%s,NOW(),%s,%s,%s,%s)""",(aid,u["id"],geo["lat"],geo["lon"],geo["acc"],geo["dist"]))
    return jsonify(ok=True,message="Attendance started successfully."),201

@app.post("/api/attendance/punch-out")
def punch_out():
    u,err=require_role("Staff","Student")
    if err:return err
    geo,msg=verify_geo(request.get_json() or {})
    if msg:return jsonify(error=msg),403
    active=one("""SELECT id FROM attendance WHERE user_id=%s AND punch_out IS NULL
                  ORDER BY punch_in DESC LIMIT 1""",(u["id"],))
    if not active:return jsonify(error="No active attendance session."),409
    q("""UPDATE attendance SET punch_out=NOW(),out_latitude=%s,out_longitude=%s,
         out_accuracy=%s,out_distance_m=%s WHERE id=%s""",
      (geo["lat"],geo["lon"],geo["acc"],geo["dist"],active["id"]))
    return jsonify(ok=True,message="Attendance ended successfully.")

@app.get("/api/attendance")
def attendance():
    u,err=require_role("Admin","Staff","Student")
    if err:return err
    return jsonify(records=attendance_rows_for(u))

@app.get("/api/students")
def students():
    u,err=require_role("Admin","Staff")
    if err:return err
    rows=q("""SELECT id,name,email,department,register_no FROM users
              WHERE role='Student' AND is_active=1 ORDER BY name""",fetch=True)
    return jsonify(students=[user_out(x) for x in rows])

@app.get("/api/admin/overview")
def admin_overview():
    u,err=require_role("Admin")
    if err:return err
    students=q("""SELECT id,name,email,department,register_no FROM users
                  WHERE role='Student' AND is_active=1 ORDER BY name""",fetch=True)
    result=[]
    for s in students:
        att=q("""SELECT COUNT(*) total,SUM(punch_out IS NOT NULL) done FROM attendance WHERE user_id=%s""",(s["id"],),True)[0]
        gr=q("""SELECT AVG(marks/max_marks*100) avg_grade FROM grades WHERE student_id=%s""",(s["id"],),True)[0]["avg_grade"] or 0
        ar=percentage(att["done"] or 0,att["total"] or 0)
        risk="High" if ar<65 or gr<50 else "Medium" if ar<75 or gr<60 else "Low"
        result.append({"id":s["id"],"name":s["name"],"registerNo":s["register_no"] or "-",
                       "department":s["department"],"attendanceRate":ar,"averageGrade":round(float(gr),1),"risk":risk})
    return jsonify(students=result)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("FLASK_PORT","5000")), debug=True)

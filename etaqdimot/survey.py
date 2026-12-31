"""Bounded, persistent market surveys. No AI calls or external dependencies."""
import csv
import io
import json
import re
import time
from collections import Counter

DEFAULT = [
    ["Siz kimsiz?", ["Maktab o'quvchisi", "Universitet talabasi", "Maktab o'qituvchisi", "OTM o'qituvchisi", "Boshqa"]],
    ["Qaysi vazifani eng ko'p bajarasiz?", ["Taqdimot", "Referat / mustaqil ish", "Konspekt", "Test / imtihon", "Dars ishlanmasi", "Tarqatma / nazorat ishi", "Boshqa"]],
    ["Qaysi vazifa eng ko'p vaqtingizni oladi?", ["Ma'lumot izlash", "Mavzuni tushunish", "Matn yozish va tahrir", "Dizayn va format", "Test / dars materiallari", "Boshqa"]],
    ["Asosan qaysi vositadan foydalanasiz?", ["ChatGPT / Gemini", "Word / PowerPoint", "Canva / Gamma", "Google / YouTube", "Telegram / ta'lim platformalari", "Hech qaysi", "Boshqa"]],
    ["Eng katta muammo nima?", ["Noto'g'ri ma'lumot", "O'zbek tili sifati", "Ko'p vaqt ketishi", "Pullik limitlar", "Telefonda noqulay", "Boshqa"]],
    ["eTaqdimot'da birinchi qaysi yangilikni xohlaysiz?", ["Referat / Word", "PDF dan taqdimot", "Konspekt / glossariy", "Test / flashcards", "Dars ishlanmasi", "Himoya nutqi", "AI repetitor", "Boshqa"]],
    ["Qaysi xizmat uchun pul to'lashga tayyorsiz?", ["Sifatli taqdimot", "Word / hujjatlar", "Test / konspekt", "Dars to'plami", "Hozircha faqat bepul", "Boshqa"]],
    ["Taklifingiz bormi? (Ixtiyoriy, shaxsiy ma'lumot yozmang.)", []],
]
TITLE = "eTaqdimot — ta'lim ehtiyojlari"
def ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS surveys (
      id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,questions TEXT NOT NULL,
      state TEXT NOT NULL DEFAULT 'draft',expires INTEGER NOT NULL DEFAULT 0,
      reward INTEGER NOT NULL DEFAULT 1)""")
    db.execute("""CREATE TABLE IF NOT EXISTS survey_responses (
      survey_id INTEGER NOT NULL,uid INTEGER NOT NULL,step INTEGER NOT NULL DEFAULT 0,
      answers TEXT NOT NULL DEFAULT '[]',waiting INTEGER NOT NULL DEFAULT 0,
      completed INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(survey_id,uid))""")
    db.execute("INSERT OR IGNORE INTO surveys(id,title,questions) VALUES(1,?,?)",(TITLE,json.dumps(DEFAULT,ensure_ascii=False)))
    db.commit()

def parse_campaign(text):
    lines=[s.strip() for s in text.splitlines() if s.strip()]
    if not 2<=len(lines)<=13 or not 1<=len(lines[0])<=100:raise ValueError("Sarlavha va 1–12 savol kerak.")
    qs=[]
    for row in lines[1:]:
        parts=[s.strip() for s in row.split("|")]
        if not 1<=len(parts[0])<=250 or len(parts)>10 or any(not 1<=len(x)<=60 for x in parts[1:]) or len(set(parts[1:]))!=len(parts[1:]):
            raise ValueError("Savol 250, variant 60 belgigacha; 9 tagacha variant.")
        if len(parts)==2:raise ValueError("Kamida ikkita variant yoki erkin savol yozing.")
        qs.append([parts[0],parts[1:]])
    return lines[0],qs

class Store:
    def __init__(self,db,lock,admins=()):
        self.db,self.lock,self.admins=db,lock,set(admins)
    def create(self,title,qs):
        with self.lock:
            db=self.db();cur=db.execute("INSERT INTO surveys(title,questions) VALUES(?,?)",(title,json.dumps(qs,ensure_ascii=False)));db.commit();return cur.lastrowid
    def list(self):
        with self.lock:
            return self.db().execute("SELECT id,title,state,expires FROM surveys ORDER BY id DESC LIMIT 10").fetchall()
    def campaign(self,sid=None):
        with self.lock:
            db=self.db()
            row=db.execute("SELECT id,title,questions,state,expires,reward FROM surveys WHERE id=?",(sid,)).fetchone() if sid else db.execute("SELECT id,title,questions,state,expires,reward FROM surveys WHERE state='open' AND expires>? ORDER BY id DESC LIMIT 1",(int(time.time()),)).fetchone()
            return self.decode(row)
    @staticmethod
    def decode(row):
        if not row:return None
        return dict(id=row[0],title=row[1],questions=json.loads(row[2]),state=row[3],expires=row[4],reward=row[5])
    @staticmethod
    def active(c):
        return bool(c and c["state"]=="open" and c["expires"]>time.time())
    def open(self,sid):
        with self.lock:
            db=self.db()
            if db.execute("SELECT 1 FROM surveys WHERE state='open' AND expires>?",(int(time.time()),)).fetchone():return False
            cur=db.execute("UPDATE surveys SET state='open',expires=? WHERE id=? AND state='draft'",(int(time.time())+7*86400,sid));db.commit();return cur.rowcount==1
    def close(self,sid):
        with self.lock:
            db=self.db();cur=db.execute("UPDATE surveys SET state='closed' WHERE id=? AND state='open'",(sid,));db.commit();return cur.rowcount==1
    def progress(self,uid,sid):
        with self.lock:
            db=self.db();row=db.execute("SELECT step,waiting,completed FROM survey_responses WHERE survey_id=? AND uid=?",(sid,uid)).fetchone()
            return row or (0,0,0)
    def answer(self,uid,sid,step,value,write=False):
        """Atomic validate, advance and credit; stale callbacks cannot grant again."""
        with self.lock:
            db=self.db()
            try:
                db.execute("BEGIN IMMEDIATE")
                c=self.decode(db.execute("SELECT id,title,questions,state,expires,reward FROM surveys WHERE id=?",(sid,)).fetchone())
                if not self.active(c) or not 0<=step<len(c["questions"]):db.rollback();return "closed"
                if not db.execute("SELECT 1 FROM users WHERE id=? AND NOT EXISTS(SELECT 1 FROM banned WHERE uid=?)",(uid,uid)).fetchone():db.rollback();return "denied"
                db.execute("INSERT OR IGNORE INTO survey_responses(survey_id,uid) VALUES(?,?)",(sid,uid))
                pos,answers,waiting,done=db.execute("SELECT step,answers,waiting,completed FROM survey_responses WHERE survey_id=? AND uid=?",(sid,uid)).fetchone()
                if done or pos!=step:db.rollback();return "stale"
                opts=c["questions"][step][1]
                if value=="write" and not write:
                    if opts and "Boshqa" not in opts:db.rollback();return "invalid"
                    db.execute("UPDATE survey_responses SET waiting=1 WHERE survey_id=? AND uid=?",(sid,uid));db.commit();return "write"
                if write:
                    if not waiting or not 1<=len(value)<=300:db.rollback();return "invalid"
                    response=value.strip()
                    if not response:db.rollback();return "invalid"
                    if opts:response="Boshqa: "+response
                elif value=="skip":
                    if opts:db.rollback();return "invalid"
                    response="—"
                elif value.isdigit() and int(value)<len(opts):
                    response=opts[int(value)]
                    if response=="Boshqa":
                        db.execute("UPDATE survey_responses SET waiting=1 WHERE survey_id=? AND uid=?",(sid,uid));db.commit();return "write"
                else:db.rollback();return "invalid"
                values=json.loads(answers)+[response];done=int(step+1==len(c["questions"]))
                db.execute("UPDATE survey_responses SET step=?,answers=?,waiting=0,completed=? WHERE survey_id=? AND uid=?",(step+1,json.dumps(values,ensure_ascii=False),done,sid,uid))
                if done and uid not in self.admins:db.execute("UPDATE users SET credits=credits+? WHERE id=?",(c["reward"],uid))
                db.commit();return "done" if done else "next"
            except Exception:
                db.rollback();raise
    def summary(self,sid):
        c=self.campaign(sid)
        if not c:return None
        with self.lock:
            rows=self.db().execute("SELECT uid,answers,completed FROM survey_responses WHERE survey_id=?",(sid,))
            counts=[Counter() for _ in c["questions"]];segments={};started=done=0
            for uid,raw,complete in rows:
                if uid in self.admins:continue
                started+=1
                if not complete:continue
                done+=1;vals=json.loads(raw)
                role=vals[0] if vals else "—"
                role="Boshqa" if role.startswith("Boshqa:") else role
                group=segments.setdefault(role,[Counter() for _ in counts]) if sid==1 else None
                for i,a in enumerate(vals):
                    key="Boshqa" if a.startswith("Boshqa:") else a
                    if not c["questions"][i][1]:key="O'tkazildi" if a=="—" else "Yozilgan taklif"
                    counts[i][key]+=1
                    if group is not None:group[i][key]+=1
            return c,started,done,counts,segments
    def export(self,sid):
        c=self.campaign(sid)
        if not c:raise ValueError("So'rovnoma topilmadi.")
        def safe(s):
            s=str(s)
            return "'"+s if s.lstrip().startswith(("=","+","-","@")) or s.startswith(("\t","\r","\n")) else s
        buf=io.StringIO();writer=csv.writer(buf);writer.writerow([safe(q[0]) for q in c["questions"]])
        with self.lock:
            for (uid,raw) in self.db().execute("SELECT uid,answers FROM survey_responses WHERE survey_id=? AND completed=1 ORDER BY uid LIMIT 10000",(sid,)):
                if uid not in self.admins:writer.writerow([safe(a) for a in json.loads(raw)])
        return buf.getvalue().encode("utf-8-sig")

class Panel:
    def __init__(self,bot,tg,store,admins,banned,register,flood,channel,bot_id,bot_name):
        self.bot,self.tg,self.store,self.admins=bot,tg,store,set(admins)
        self.banned,self.register_user,self.flood=banned,register,flood
        self.channel,self.bot_id,self.bot_name=channel,bot_id,bot_name
    def uid(self,msg):
        uid=getattr(getattr(msg,"from_user",None),"id",None)
        chat=getattr(msg,"chat",None)
        return uid if uid and getattr(chat,"type",None)=="private" and chat.id==uid and not self.banned(uid) else None
    def keyboard(self,rows):
        kb=self.tg.InlineKeyboardMarkup()
        for row in rows:kb.row(*(self.tg.InlineKeyboardButton(t,callback_data=d) for t,d in row))
        return kb
    def link(self,sid):
        return f"https://t.me/{self.bot_name}?start=survey_{sid}"
    def invite(self,sid):
        return (f"📣 eTaqdimot rasmiy kanali ochildi! {('https://t.me/'+self.channel[1:]) if self.channel else ''}\n\n"
                "🎁 Ta'limga oid qisqa so'rovnomada qatnashing va yakunlaganingizda +1 bepul taqdimot oling. "
                "Kanalga obuna bo'lish majburiy emas.\n"+self.link(sid))
    def admin(self,uid):
        lines=["📊 Tadqiqot — so'rovnomalar","/surveyopen ID — 7 kunga ochish","/surveyclose ID — yopish","/surveyresults ID — umumiy natijalar","/surveysegment ID — segmentlar","/surveyexport ID — Excel uchun CSV",
               "/surveyinvite ID — tarqatish matni","/surveynew Sarlavha\nSavol | Variant 1 | Variant 2\nErkin savol",""]
        for sid,title,state,expires in self.store.list():
            if state=="open" and expires<=time.time():state="expired"
            lines.append(f"{sid}. {title} — { {'draft':'qoralama','open':'ochiq','closed':'yopiq','expired':'muddati tugagan'}.get(state,state)}")
        self.bot.send_message(uid,"\n".join(lines))
    def render(self,uid,c,mid=None):
        if not self.store.active(c):return self.bot.send_message(uid,"So'rovnoma hozir ochiq emas.")
        step,waiting,done=self.store.progress(uid,c["id"])
        if done:return self.bot.send_message(uid,"✅ Siz bu so'rovnomada qatnashgansiz.")
        q,opts=c["questions"][step];prefix=f"sv:{c['id']}:{step}:"
        text=f"📋 {c['title']}\n{step+1}/{len(c['questions'])} · "+("🟦"*step+"⬜"*(len(c["questions"])-step))+f"\n\n{q}"
        rows=[[(v,prefix+str(i))] for i,v in enumerate(opts)] if opts else [[("✍️ Yozish",prefix+"write")],[("O'tkazib yuborish",prefix+"skip")]]
        rows.append([("Keyin davom etish",prefix+"pause")])
        kb=self.keyboard(rows)
        if mid:
            try:self.bot.edit_message_text(text,uid,mid,reply_markup=kb);return
            except Exception:pass
        self.bot.send_message(uid,text,reply_markup=kb)
    def finish(self,uid,c):
        kb=self.tg.InlineKeyboardMarkup()
        if self.channel:kb.add(self.tg.InlineKeyboardButton("📢 Rasmiy kanal",url="https://t.me/"+self.channel[1:]))
        text="✅ Rahmat! Javoblaringiz qabul qilindi. "+("Admin sinovi: bonus berilmadi." if uid in self.admins else "🎁 Balansingizga +1 ta taqdimot qo'shildi.")
        self.bot.send_message(uid,text,reply_markup=kb)
    def after(self,uid,c,step,result,mid=None):
        if result=="write":
            self.bot.send_message(uid,f"✍️ So'rovnoma javobi [{c['id']}:{step}]\nJavobingizni shu xabarga reply qilib yozing (300 belgigacha). Shaxsiy ma'lumot kiritmang.",reply_markup=self.tg.ForceReply(selective=False))
        elif result=="done":
            if mid:
                try:self.bot.edit_message_reply_markup(uid,mid,reply_markup=None)
                except Exception:pass
            self.finish(uid,c)
        elif result in ("next","stale"):self.render(uid,c,mid)
        else:self.bot.send_message(uid,"Javob qabul qilinmadi. /survey orqali qayta oching.")
    def register(self):
        b=self.bot
        @b.message_handler(commands=["survey","start"],func=lambda m:(m.text or "").split()[0].split("@")[0]=="/survey" or bool(re.fullmatch(r"/start(?:@\w+)? survey_\d{1,9}",m.text or "")))
        def entry(m):
            uid=self.uid(m)
            if not uid:return
            raw=(m.text or "").split();sid=int(raw[1][7:]) if len(raw)==2 and re.fullmatch(r"survey_\d{1,9}",raw[1]) else None
            c=self.store.campaign(sid)
            if not self.store.active(c):b.send_message(uid,"So'rovnoma hozir ochiq emas.");return
            if not self.flood(uid):return
            self.register_user(uid,getattr(m.from_user,"username",None))
            self.render(uid,c)
        @b.callback_query_handler(func=lambda c: (c.data or "").startswith("sv:"))
        def cb(call):
            # Callback message sender is bot; bind chat to actual clicking user.
            uid=getattr(call.from_user,"id",None)
            chat=getattr(call.message,"chat",None)
            if not uid or getattr(chat,"type",None)!="private" or chat.id!=uid or self.banned(uid) or not self.flood(uid):
                b.answer_callback_query(call.id);return
            match=re.fullmatch(r"sv:(\d{1,9}):(\d{1,2}):(\d|write|skip|pause)",call.data or "")
            b.answer_callback_query(call.id)
            if not match:return
            sid,step,val=match.groups();sid=int(sid);step=int(step)
            c=self.store.campaign(sid)
            if not self.store.active(c):b.send_message(uid,"So'rovnoma yopilgan.");return
            if val=="pause":
                b.send_message(uid,"Saqlangan javoblarni /survey orqali davom ettirishingiz mumkin.");return
            self.after(uid,c,step,self.store.answer(uid,sid,step,val),call.message.message_id)
        def reply_match(m):
            src=getattr(m,"reply_to_message",None)
            return bool(src and getattr(getattr(src,"from_user",None),"id",None)==self.bot_id and re.match(r"^✍️ So'rovnoma javobi \[\d+:\d+\]\n",getattr(src,"text","") or ""))
        @b.message_handler(content_types=["text"],func=reply_match)
        def reply(m):
            uid=self.uid(m)
            if not uid or not self.flood(uid):return
            sid,step=map(int,re.match(r"^✍️ So'rovnoma javobi \[(\d+):(\d+)\]",m.reply_to_message.text).groups())
            c=self.store.campaign(sid)
            if not self.store.active(c):b.send_message(uid,"So'rovnoma yopilgan.");return
            self.after(uid,c,step,self.store.answer(uid,sid,step,m.text,write=True))
        @b.message_handler(commands=["surveyadmin","surveynew","surveyopen","surveyclose","surveyresults","surveysegment","surveyexport","surveyinvite"])
        def management(m):
            uid=self.uid(m)
            if uid not in self.admins:return
            parts=(m.text or "").split(maxsplit=1);cmd=parts[0].split("@")[0];arg=parts[1] if len(parts)>1 else ""
            if cmd=="/surveyadmin":self.admin(uid);return
            if cmd=="/surveynew":
                try:title,qs=parse_campaign(arg);sid=self.store.create(title,qs);b.send_message(uid,f"Qoralama #{sid}. Ochish: /surveyopen {sid}")
                except ValueError as e:b.send_message(uid,str(e))
                return
            if not re.fullmatch(r"[1-9]\d{0,8}",arg.strip()):b.send_message(uid,"So'rovnoma ID raqamini yozing. /surveyadmin");return
            sid=int(arg)
            if cmd=="/surveyopen":
                ok=self.store.open(sid);b.send_message(uid,("✅ 7 kunga ochildi.\n"+self.invite(sid)) if ok else "Ochilmagan qoralama kerak; boshqa faol so'rovnoma bo'lmasin.");return
            if cmd=="/surveyclose":b.send_message(uid,"✅ Yopildi." if self.store.close(sid) else "Faol so'rovnoma topilmadi.");return
            c=self.store.campaign(sid)
            if not c:b.send_message(uid,"Topilmadi.");return
            if cmd=="/surveyinvite":
                b.send_message(uid,self.invite(sid) if self.store.active(c) else "Avval so'rovnomani oching.");return
            if cmd=="/surveyexport":
                f=io.BytesIO(self.store.export(sid));f.name=f"survey_{sid}.csv";b.send_document(uid,f,caption="Excel / CSV · 10 000 tagacha yakunlangan javob, ID va username yo'q.");return
            c,started,done,counts,segments=self.store.summary(sid)
            lines=[f"📊 {c['title']}\nBoshlagan: {started} · Yakunlagan: {done}"]
            groups=segments.items() if cmd=="/surveysegment" and sid==1 else [("Jami",counts)]
            for role,group in groups:
                lines.append("\n"+role)
                for i,q in enumerate(c["questions"]):
                    lines.append(f"{i+1}. {q[0]}")
                    lines.extend(f"• {k}: {v}" for k,v in group[i].most_common())
            # Send bounded chunks of complete lines.
            chunk=""
            for line in lines:
                if len(chunk)+len(line)>3500:b.send_message(uid,chunk);chunk=""
                chunk+=line+"\n"
            if chunk:b.send_message(uid,chunk)

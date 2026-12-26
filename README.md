# TING KARAOKE PARTY 2027

เว็บคาราโอเกะร่วมกันสำหรับปาร์ตี้ปีใหม่ ธีม Luxury Gold — ดำ/ทอง  
แขกไม่ต้องสมัครสมาชิก ใช้ชื่อเล่นและเข้าห้องด้วย QR Code ได้

## คุณสมบัติ
- สร้างห้องและลิงก์เชิญ
- ผู้ร่วมงานเพิ่มลิงก์ YouTube จากมือถือ
- คิวเพลงและสถานะห้องอัปเดตผ่าน Server-Sent Events
- จำกัด 5 เพลงต่อผู้ร่วมงาน และ 150 เพลงรอคิว
- ผู้ดูแลสั่งพัก เล่นต่อ ข้าม ล้างคิว และปิดห้องได้
- ใช้ YouTube IFrame Player ไม่ใช้ YouTube Data API
- เครดิต WaterMusic แสดงในหน้าเว็บ

## เริ่มใช้งานในเครื่อง
ต้องมี Python 3.10+

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8080
```
เปิด http://localhost:8080

## เผยแพร่ Public ด้วย Render
1. สร้าง GitHub repository ใหม่และอัปโหลดไฟล์ทั้งหมดในโฟลเดอร์นี้
2. เข้า https://render.com/ แล้วเชื่อมบัญชี GitHub
3. เลือก New > Blueprint แล้วเลือก repository นี้ (ใช้ `render.yaml`)
4. ตรวจสอบ Persistent Disk และ Deploy
5. เมื่อ deploy เสร็จ จะได้ URL HTTPS สาธารณะ
6. เปิด URL บนจอทีวี กด “สร้างห้องปาร์ตี้” ตั้งชื่อห้องและรหัสผู้ดูแล
7. ให้เพื่อนสแกน QR ที่จอทีวี หรือเข้าลิงก์ `/r/รหัสห้อง`

**หมายเหตุ:** การเก็บฐานข้อมูลถาวรต้องใช้บริการที่มี persistent disk หรือ PostgreSQL ที่ตั้งค่าไว้ ห้ามใช้ instance แบบ ephemeral สำหรับงานจริง  
ตั้ง `DATABASE_PATH` ให้ชี้ไปยัง disk ที่ mount อยู่

## ข้อควรทราบ
- YouTube IFrame API อาจไม่อนุญาต autoplay พร้อมเสียงจนกว่าจะมีการแตะ/คลิกเริ่มเล่นบนจอ Host หนึ่งครั้ง
- บางวิดีโอปิดการฝัง, ถูกจำกัดอายุ/ภูมิภาค หรือถูกลบ จะเล่นไม่ได้
- โค้ดรุ่นเริ่มต้นนี้รับ URL YouTube โดยตรง ไม่ค้นหาชื่อเพลง เพราะไม่ใช้ YouTube Data API
- ใช้เฉพาะวิดีโอที่ผู้ใช้มีสิทธิ์เข้าถึง และปฏิบัติตามข้อกำหนด YouTube

## เครดิตและใบอนุญาต
แนวคิดและโครงงานตั้งต้น: [WaterMusic](https://github.com/Tonwalter888/WaterMusic) โดย Tonwalter888  
โปรเจกต์ต้นทางเผยแพร่ภายใต้ GNU GPL v3.0 (GPL-3.0-or-later)  
แพ็กเกจนี้เป็นการพัฒนาแยกต่างหากและไม่ได้บรรจุไฟล์ซอร์สของ WaterMusic หากภายหลังนำซอร์สต้นฉบับมาใช้หรือดัดแปลง ต้องคงประกาศลิขสิทธิ์และปฏิบัติตามเงื่อนไข GPL  

# Boring Room (Python)

เกมยิงปืนแบบตู้อาเขตบนมือถือ ใช้มือเป็นปืน เปลี่ยนห้องธรรมดาให้เป็นห้องที่มันส์ที่สุด
ตัวเกมเขียนด้วย **Python ทั้งหมด** และทำงานในเบราว์เซอร์ผ่าน **PyScript 0.7.31 / Pyodide 314 (Python 3.14)**
ส่วน hand tracking ใช้ MediaPipe Hand Landmarker ของ Google (JS/WASM) ซึ่ง Python เรียกใช้ผ่าน FFI

## เอาขึ้นเว็บ (Netlify Drop)
1. แตกไฟล์ zip จะได้โฟลเดอร์ `boring-room-python`
2. เปิด https://app.netlify.com/drop แล้วลาก **ทั้งโฟลเดอร์** ไปวาง
3. กด **Claim** (ต้องมีบัญชี Netlify) ไม่อย่างนั้นเว็บจะถูกลบใน 1 ชั่วโมง
4. เปิดลิงก์ `https://….netlify.app` บนมือถือด้วย Chrome หรือ Safari (ห้ามเปิดผ่าน LINE หรือ Facebook)

ครั้งแรกจะโหลดประมาณ 10 MB (Python runtime) และ 8 MB (โมเดล hand tracking) ระหว่างนั้นปุ่ม START จะกดไม่ได้ ครั้งต่อไปเบราว์เซอร์จะ cache ไว้

## ไฟล์
| ไฟล์ | หน้าที่ |
|---|---|
| `index.html` | หน้าตา (HTML/CSS) หน้า Title, กติกา, แผงตั้งค่า และโหลด PyScript |
| `pyscript.toml` | บอก PyScript ให้คัดลอกโมดูล Python เข้าไปในเบราว์เซอร์ |
| `main.py` | จุดเริ่มต้น: ผูกปุ่ม, input, main loop |
| `config.py` | **กติกาและคะแนน** (แก้ตัวเลขที่นี่), ตารางเกรด, URL ของ MediaPipe |
| `gesture.py` | ตรวจท่าปืน, คำนวณเป้าเล็ง, ไกนิ้วโป้ง, One Euro filter |
| `camera.py` | เปิดกล้อง + ข้อความแจ้งปัญหากล้องเป็นภาษาไทย + โหลด MediaPipe |
| `game.py` | สถานะเกม: ศัตรู, หน่วยพิเศษ + ตัวประกัน, กระดาษเกรด, คะแนน, จบเกม |
| `render.py` | วาดทุกอย่างบน canvas: ตัวละคร, HUD, ใบเกรด + ตราประทับ, เป้าเล็ง |
| `audio.py` | เสียงประกอบสังเคราะห์ด้วย WebAudio |
| `assets/` | ใบหน้าตัวประกัน 4 คน และภาพห้องสำหรับหน้า Title / โหมดทดสอบ |

## ทดสอบในเครื่อง
กล้องต้องใช้ https หรือ localhost:
```bash
cd boring-room-python
python -m http.server 8000
# เปิด http://localhost:8000
```
เปิดไฟล์ `index.html` ตรงๆ ไม่ได้ เพราะ PyScript ต้องโหลดไฟล์ .py ผ่านเว็บเซิร์ฟเวอร์

**โหมดทดสอบ (เล่นด้วยเมาส์/แตะ ไม่ใช้กล้อง):** เติม `#test` ท้ายลิงก์ เช่น `https://….netlify.app/#test` แล้วกด START

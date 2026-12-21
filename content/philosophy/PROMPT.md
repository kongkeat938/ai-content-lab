# บทประพันธ์ปรัชญาชีวิต 3 นาที — เทมเพลตที่ K ใช้

K, 2026-12-21: "จงแต่งบทประพันธ์ ปรัชญาชีวิต เกี่ยวกับ ... ความยาวประมาณ 3 นาที"
ใช้เทมเพลตนี้กับ Gemini แล้วเอาไฟล์ที่ได้ลง `content/philosophy/<slug>/` ตามรูปแบบ
`01_open.txt ... 08_close.txt` + `hook.txt` (หนึ่งประโยคต่อบรรทัด) แล้วรัน:

    REFUSE_GTTS=1 python3 scripts/make_compilation.py --out work/<slug>/audio.mp3 \
        --part "content/philosophy/<slug>/0*.txt" --hook "$(cat content/philosophy/<slug>/hook.txt)" \
        --work work/<slug> --minutes 0
    python3 scripts/gen_cover_image.py --style genx --width 3840 --height 2160 \
        --min-width 3840 --min-height 2160 --prompt "..." --out work/<slug>/cover.jpg
    python3 scripts/make_night_video.py --audio work/<slug>/audio.mp3 \
        --image work/<slug>/cover.jpg --out work/<slug>/video.mp4 --title "<ชื่อคลิป>"
    python3 scripts/watch_listen.py --video work/<slug>/video.mp4 --expect "<เรื่อง>" --record
    python3 scripts/upload_gate.py --kind long --video work/<slug>/video.mp4 \
        --image work/<slug>/cover.jpg --bed work/<slug>/audio.mp3
    python3 scripts/af_upload.py --file work/<slug>/video.mp4 --title "..." \
        --description "..." --kind long --privacy public \
        --expect-channel UCI6EfsgM1HNjrYvigxyrQ --record content/upload_log.json

## คำสั่งที่ใช้กับ Gemini

    จงแต่งบทประพันธ์ ปรัชญาชีวิต เกี่ยวกับ <หัวข้อ> ความยาวประมาณ 3 นาที

    โครงที่ได้ผล (จากเรื่อง "การไว้ใจคน"):
    1. เปิดด้วยภาพกว้าง ๆ ของชีวิต ที่ผู้อ่านเห็นตัวเอง
    2. อุปมา (ภาพเดียวที่จำได้ เช่น สะพาน / กุญแจ / กำแพง)
    3. อาการของคนที่เจ็บ (สิ่งที่ผู้อ่านทำจริง)
    4. คำถามที่ค้างในใจ
    5. คำตอบที่พลิกมุม (ไม่ใช่ ขาว-ดำ)
    6. วิธีทำจริง เป็นขั้น ๆ
    7. กลับมาที่คุณค่าในตัวเอง
    8. ปิดด้วยประโยคที่ยกใจขึ้น

    กติกา: ภาษาไทยล้วน ไม่มีตัวเลข ไม่มีอิโมจิ ไม่มีศัพท์เทศนิค
    ไม่พูดถึงศาสนาใดศาสนาหนึ่ง ใช้ "ธรรมชาติของมนุษย์" แทน
    ทุกย่อหน้าต้องมีประโยคที่คนอยากแคปไปโพสต์

## คลังหัวข้อ (ยังไม่ได้ทำ)
- ความกตัญญู — ผู้ที่รู้คุณคนมักไปได้ไกลกว่าคนที่เก่งกว่า
- การเลือกคบคน — ห้องที่เราเข้าไปอยู่ทุกวัน คือชะตาชีวิตของเรา
- การวางทิฐิ — คนที่ยอมผิดก่อน ไม่ได้แพ้ แต่ได้ความสัมพันธ์คืน
- การให้อภัยตัวเอง — ศัตรูที่ดื้อที่สุดคือเสียงในหัวของเรา
- ความเงียบ — คนที่พูดน้อยมักเห็นมาก
- การรอ — บางอย่างไม่ได้มาช้า แค่ยังไม่ถึงเวลา
- ความพอดี — ชีวิตที่ไม่ต้องสุดโต่ง
- การปล่อยมือ — สิ่งที่ยึดไว้แน่นที่สุด คือสิ่งที่ทำให้เราเจ็บที่สุด

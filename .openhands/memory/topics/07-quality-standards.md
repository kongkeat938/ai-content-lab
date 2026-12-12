# 07 · มาตรฐานคุณภาพภาพ/เสียง (K 2026-12-05)

K: "ไปค้นหาวิธีฟัง ดูและแยกแยะจากแหล่งข้อมูลต่างๆ ที่น่าเชื่อถือ … แล้วเอามาใช้งาน"

## หลัก
Reviewer (LLM) เป็น **ความเห็น ไม่ใช่ตาชั่ง** — cut เดิมที่ไม่เปลี่ยนเลยเคยได้ 9 แล้ว 5 (2026-11-17).
ดังนั้นทุกคลิปต้องผ่าน **สองชั้น**: ตัวเลขที่วัดซ้ำได้ (`scripts/av_quality.py`) + reviewer ที่ตอบ
**ACR 5 ระดับของ ITU-T P.910 §8.1** (5 Excellent / 4 Good / 3 Fair / 2 Poor / 1 Bad) โดย **พื้น = 4**.

## ตัววัดและมาตรฐานที่มา
| ตัววัด | วิธี | ที่มา |
|---|---|---|
| blockiness | ffmpeg `blockdetect` (periodic-edge) | ตระกูล ITU-T J.341 |
| blur | ffmpeg `blurdetect` (edge width) | ffmpeg |
| **banding** | **CAMBI** | Netflix, Tandon et al. PCS 2021, arXiv:2102.00079 (~5 = เริ่มน่ารำคาญ) |
| sharpness | variance of Laplacian | Pech-Pacheco et al. 2000 |
| loudness/TP/เงียบ | `ebur128` | ITU-R BS.1770-4 (= EBU R128) |
| คะแนนรวม | ACR 5 ระดับ | ITU-T P.910 §8.1 |

## เพดานที่ตั้ง (calibrated 2026-12-05)
`MAX_BLOCK 6` · `MAX_BLUR 12` · `MAX_CAMBI 5` · `MIN_SHARPNESS 120` · `MIN_CONTRAST 40` ·
LUFS −14 ±1.5 · TP ≤ −1 dBTP · เงียบ ≤ 35% · `MIN_MOS 4`

## ตัวเลขจริง
- **Short 114 (ส่งจริง):** block 2.7 · blur 5.8 · CAMBI 3.4 · sharp 348 · −14.2 LUFS → **PASS**
- **Motion 202:** CAMBI **14.7** (วงแหวนรอบดวงจันทร์) → REFUSE; หลัง dither → CAMBI **0.0** · sharp 249 → PASS
- **คลิปที่ทำเสีย:** CAMBI 13.1 · sharp 29 · −29.7 LUFS → REFUSE 4 ข้อ
- **`content/af_shorts/af_sunset_short.mp4`** (asset เก่า): block 12.4 · CAMBI 13.5 → REFUSE

## กับดักที่เจอ
- **Ubuntu ffmpeg ไม่มี libvmaf** (CI) → proxy `banding_plateau` (สัดส่วนพิกเซลใน run แบน ≥8 px
  ครึ่งบน; 0.19 จริง / 0.85–0.93 ติดแบน; เพดาน 0.60). **ห้ามใส่ CAMBI ลง `unmeasured` เมื่อ libvmaf หาย**
  — รอบแรกทำแบบนั้น = ทุกคลิปบนเครื่องนั้นเป็น BLIND.
- **banding 8-bit แก้ด้วย dither:** `make_motion_short` เติม `noise=alls=6:allf=t` ท้าย `VG.GRADE`.
- **sharpness วัดทั้งเฟรม** ไม่ใช่แถบล่าง — caption ของ motion อยู่กลางจอ (K สั่งเลี่ยง UI).
- **`Image.effect_noise` มี RNG ของตัวเอง** → seed เดิมไม่ได้ byte เดิม; ใช้ `np.random.default_rng(seed)`.
- วัดไม่ได้ = **BLIND ไม่ใช่ผ่าน** (exit 2).

## ตัวพิสูจน์
`scripts/test_av_quality.py` สร้างคลิปสะอาด 4K + คลิปเสียจากตัวสร้างจริง แล้ว fail ถ้าแยกไม่ออก
หรือถ้า proxy (เครื่องไม่มี libvmaf) แยกไม่ออก.

## Measured 2026-12-12
- Thai on screen: ffmpeg `drawtext` does not shape Thai vowels/tone marks; use `.ass` +
  `subtitles` (libass). `alimiter` must run `level=0`. `out/bed.m4a` carries a voice, so music
  beds live in `assets/music/`.
- A `drawtext`-free card still needs `fade-in 1 s` (4 s buried the hook; +12 dB measured 11-12).

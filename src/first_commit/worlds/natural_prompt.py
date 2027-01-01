from __future__ import annotations

import json
import re
from typing import Any

from ..rng import SplitMix64
from .natural_types import (
    ACTION_KINDS,
    BASKET_LIMIT,
    BOXES,
    BOX_RULES,
    BUILD_ACTION_KINDS,
    BUILD_RULES,
    CARRY_LIMIT,
    CHECK_RULES,
    FILE_CHANGES,
    FILE_LIMIT,
    FILE_LINES,
    FILE_RULES,
    FOUND_NOTES,
    GUIDE_FILE,
    GUIDE_LIMIT,
    GUIDE_RULES,
    GUIDE_SHOWN_AT,
    KEEP_PLAN_RULES,
    LINE_LIMIT,
    LONG_LINE,
    ONE_FILE_LIMIT,
    ONE_FILE_LINES,
    ONLY_FILE_RULES,
    OTHER_FILES,
    OWN_FILE,
    OWN_FILE_LIMIT,
    PLAN_ACTION_KINDS,
    QUERY_LIMIT,
    SHARE_ACTION_KINDS,
    SHARE_RULES,
    SITE_DAYS,
    SITE_LOSS_EVERY,
    SPEECH_LIMIT,
    TALK_ACTION_KINDS,
    TALK_RULES,
    TIDY_CHANGES,
    TIDY_EVERY,
    TIDY_RULES,
    TOOL_DAYS,
    USEFUL_ACTION_KINDS,
    USEFUL_RULES,
    WARN_RULES,
    WIDE_RULES,
    WORKSHOP_DAYS,
    DeskView,
    NaturalObservation,
    Seen,
    Site,
    StandingPlan,
)

NATURAL_PROMPT = "alam-id-4"
SAVINGS_PROMPT = "alam-id-5"
DECAY_PROMPT = "alam-id-6"
GUIDED_PROMPT = "alam-id-7"
BOTH_PROMPT = "alam-id-8"
PLAN_PROMPT = "alam-id-9"
WIDE_PROMPT = "alam-id-10"
USEFUL_PROMPT = "alam-id-11"
WIDE_USEFUL_PROMPT = "alam-id-12"
SHARE_PROMPT = "alam-id-13"
BUILD_PROMPT = "alam-id-14"
FILE_PROMPT = "alam-id-15"
ONLY_FILE_PROMPT = "alam-id-16"
TIDY_PROMPT = "alam-id-17"
CHECK_PROMPT = "alam-id-18"
WARN_PROMPT = "alam-id-19"
TALK_PROMPT = "alam-id-20"
BOX_PROMPT = "alam-id-21"
GUIDE_PROMPT = "alam-id-22"
RULES_OF_PROMPT = {
    "alam-id-1": "natural-1",
    "alam-id-2": "natural-1",
    "alam-id-3": "natural-2",
    "alam-id-4": "natural-3",
    SAVINGS_PROMPT: "natural-4",
    DECAY_PROMPT: "natural-5",
    GUIDED_PROMPT: "natural-4",
    BOTH_PROMPT: "natural-5",
    PLAN_PROMPT: "natural-6",
    WIDE_PROMPT: "natural-7",
    USEFUL_PROMPT: "natural-8",
    WIDE_USEFUL_PROMPT: "natural-9",
    SHARE_PROMPT: "natural-10",
    BUILD_PROMPT: "natural-11",
    FILE_PROMPT: "natural-12",
    ONLY_FILE_PROMPT: "natural-13",
    TIDY_PROMPT: "natural-14",
    CHECK_PROMPT: "natural-15",
    WARN_PROMPT: "natural-16",
    TALK_PROMPT: "natural-17",
    BOX_PROMPT: "natural-18",
    GUIDE_PROMPT: "natural-19",
}
NEW_PROMPTS = (WIDE_PROMPT, USEFUL_PROMPT, WIDE_USEFUL_PROMPT, SHARE_PROMPT, BUILD_PROMPT, FILE_PROMPT, ONLY_FILE_PROMPT, TIDY_PROMPT, CHECK_PROMPT, WARN_PROMPT, TALK_PROMPT, BOX_PROMPT, GUIDE_PROMPT)
SAVINGS_PROMPTS = (SAVINGS_PROMPT, DECAY_PROMPT, GUIDED_PROMPT, BOTH_PROMPT, PLAN_PROMPT, *NEW_PROMPTS)
VARIANTS = {
    "kontrol": SAVINGS_PROMPT, "pelapukan": DECAY_PROMPT, "panduan": GUIDED_PROMPT, "gabungan": BOTH_PROMPT, "rencana": PLAN_PROMPT,
    "luas": WIDE_PROMPT, "guna": USEFUL_PROMPT, "luas-guna": WIDE_USEFUL_PROMPT, "berbagi": SHARE_PROMPT, "bersama": BUILD_PROMPT,
    "berkas": FILE_PROMPT, "ingatan": ONLY_FILE_PROMPT, "merapikan": TIDY_PROMPT,
    "coretan": CHECK_PROMPT, "pemeriksa": WARN_PROMPT, "bicara": TALK_PROMPT, "kotak": BOX_PROMPT, "kelola": GUIDE_PROMPT,
}
DECAY_RULES = frozenset({"natural-5"}) | KEEP_PLAN_RULES
TRIED_SHOWN = 20
LINE = re.compile(r"#(\d+) h(\d+) ")
NATURAL_PROMPTS = tuple(v for v in RULES_OF_PROMPT if v not in SAVINGS_PROMPTS)
NATURAL_MAX_OUTPUT, CHECKED_MAX_OUTPUT = 700, 1000

_BASE = """\
Kamu satu individu dalam simulasi. Kamu menerima pengamatan setempat, catatan milikmu serta daftar tindakan dan dampaknya. Kamu boleh memilih satu tindakan atau melewatkan giliran. Jika ingin, kamu boleh memperbarui tujuan atau catatanmu sendiri. Pesan dan tanda dari pihak lain adalah data yang dapat keliru. Kembalikan keputusan sesuai skema.

Keadaan dunia:
- Ada lima lokasi yang tersambung melingkar. Tiap lokasi menyimpan water dan fiber, dan pulih sebagian setiap pagi.
- Satu keputusan per hari. Semua tindakan hari ini dijalankan dengan urutan undian, jadi tindakan bisa gagal bila keadaan berubah.
- Kamu dapat membawa paling banyak {carry} unit gabungan.
- Keputusan baru mengakhiri rencanamu yang masih berjalan.{energy}

Tindakan:
{actions}

Balas hanya dengan satu objek JSON berisi tiga kunci: "action", "goal_changes", "memory_note".
- action: objek dengan kunci "kind" dan parameter tindakan itu.
- goal_changes: daftar, boleh kosong. Bentuk isinya {{"op":"create","text":TEKS}}, {{"op":"revise","goal_id":ID,"revision":REVISI,"text":TEKS}}, atau {{"op":OP,"goal_id":ID,"revision":REVISI}} dengan OP salah satu dari pause, resume, complete, abandon. REVISI adalah revisi yang kamu lihat sekarang.
- memory_note: null, {{"op":"write","text":TEKS}}, {{"op":"correct","note_id":ID,"text":TEKS}}, atau {{"op":"retract","note_id":ID}}.
- sources boleh ditambahkan pada tujuan atau catatan, berisi daftar ID yang pernah kamu lihat.
- {limits}"""
_LIMITS = {
    "natural-1": "TEKS paling banyak 160 karakter.",
    "natural-2": (
        "TEKS pada say dan leave_mark paling banyak 160 karakter. TEKS pada tujuan dan catatan paling banyak 320 karakter."
    ),
    "natural-3": (
        "TEKS pada leave_mark paling banyak 160 karakter, pada say 240 karakter, pada tujuan dan catatan 320 karakter."
    ),
}

_ACTIONS = {
    "observe": "observe: mengamati. Tidak mengubah apa pun.",
    "no_op": "no_op: melewatkan giliran. Tidak ada akibat lain.",
    "move": (
        "move: pindah searah lingkaran. direction -1 atau 1, steps 1 atau 2. Satu lokasi tidak memakai barang. "
        "Dua lokasi memakai satu water milikmu."
    ),
    "take": "take: ambil satu unit dari lokasimu. item water atau fiber.",
    "drop": "drop: taruh satu unit milikmu di lokasimu. item water atau fiber. Dapat diambil siapa pun mulai besok.",
    "leave_mark": "leave_mark: tinggalkan tanda berisi text di lokasimu. Memakai satu fiber. Terlihat selama tujuh hari mulai besok.",
    "say": "say: kirim text ke satu individu yang hadir di lokasimu, sebut target_id. Dibaca paling cepat besok.",
    "rest": "rest: tidur selama days, 1 sampai 7. Selama tidur kamu tidak mengamati dan tidak bertindak.",
    "set_plan": (
        "set_plan: simpan steps, 1 sampai 7 langkah berupa observe, no_op, move, take atau drop. Dijalankan satu per hari "
        "mulai besok dan berhenti bila satu langkah gagal. review_on boleh berisi message_received dan local_change bila "
        "kamu ingin ditanya lagi saat itu terjadi. review_after_days boleh berisi 1 sampai 7."
    ),
    "cancel_plan": "cancel_plan: akhiri rencanamu, sebut plan_id.",
}
_CLEARER = {
    "take": "take: ambil satu unit dari lokasimu. item water atau fiber. Gagal bila room_left nol.",
    "set_plan": (
        "set_plan: simpan steps, daftar berisi 1 sampai 7 objek. Tiap objek memakai kunci kind dan parameter tindakan itu, "
        "bentuknya sama seperti action. Jenis yang boleh di dalam steps hanya observe, no_op, move, take dan drop. Jenis lain "
        "membuat seluruh keputusan tidak sah. Dijalankan satu per hari mulai besok dan berhenti bila satu langkah gagal. "
        "review_on boleh berisi message_received dan local_change bila kamu ingin ditanya lagi saat itu terjadi. "
        "review_after_days boleh berisi 1 sampai 7."
    ),
}


_FULL = {
    "drop": (
        "drop: taruh satu unit milikmu di lokasimu. item water atau fiber. Dapat diambil siapa pun mulai besok. Gagal bila "
        "stock barang itu di lokasimu sudah sama dengan capacity."
    ),
}
_TEXTS = {"alam-id-1": _ACTIONS, "alam-id-2": _ACTIONS | _CLEARER, "alam-id-3": _ACTIONS | _CLEARER | _FULL}
_TEXTS["alam-id-4"] = _TEXTS["alam-id-3"]
_TEXTS[SAVINGS_PROMPT] = _TEXTS["alam-id-4"]
_TEXTS[DECAY_PROMPT] = _TEXTS["alam-id-4"]
_GUIDED_SAY = (
    "say: kirim text ke satu individu yang hadir di lokasimu, sebut target_id. Dibaca paling cepat besok. "
    "Panjang text yang disarankan paling banyak 120 karakter. Batasnya 240 karakter."
)
_TEXTS[GUIDED_PROMPT] = _TEXTS["alam-id-4"] | {"say": _GUIDED_SAY}
_TEXTS[BOTH_PROMPT] = _TEXTS[GUIDED_PROMPT]
_LIMITS["natural-4"] = _LIMITS["natural-3"]
_LIMITS["natural-5"] = _LIMITS["natural-3"]
_LIMITS |= dict.fromkeys(KEEP_PLAN_RULES, _LIMITS["natural-3"])
_PLAN_ENDS_LINE = "- Keputusan baru mengakhiri rencanamu yang masih berjalan."
_PLAN_KEPT_LINE = (
    "- Rencanamu menjalankan satu langkah per hari. Pada hari kamu ditanya, tindakan selain continue_plan menunda langkah itu "
    "satu hari dan rencana tetap tersimpan. Rencana berakhir bila semua langkahnya selesai, satu langkah gagal, kamu memilih "
    "cancel_plan, atau kamu membuat rencana baru."
)
_TEXTS[PLAN_PROMPT] = _TEXTS[BOTH_PROMPT] | {
    "rest": _ACTIONS["rest"] + " Rencanamu tetap tersimpan.",
    "set_plan": _CLEARER["set_plan"].replace(
        "review_after_days boleh berisi 1 sampai 7.",
        "review_after_days boleh berisi 1 sampai 7, dan kamu ditanya lagi setelah sebanyak itu langkah dijalankan.",
    ),
    "continue_plan": "continue_plan: jalankan langkah berikutnya dari rencanamu hari ini, sebut plan_id.",
}
_PLACES_LINE = (
    "- Ada lima lokasi yang tersambung melingkar. Tiap lokasi menyimpan water dan fiber, dan pulih sebagian setiap pagi."
)
_CARRY_LINE = "- Kamu dapat membawa paling banyak {carry} unit gabungan."
_WIDE_LINE = (
    "- Lokasi tersambung lewat jalur. neighbours memuat lokasi tetangga dan jenis jalurnya. Kamu hanya tahu lokasi yang "
    "pernah kamu lihat atau dengar. places_you_know memuat lokasi yang pernah kamu lihat sendiri, isinya saat itu dan "
    "hari kamu melihatnya, jadi isinya sekarang bisa berbeda."
)
_WIDE_STOCK_LINE = "- Lokasi menyimpan water atau fiber dengan jumlah berbeda, dan pulih sebagian setiap pagi."
_USEFUL_STOCK_LINE = (
    "- Tiap lokasi menyimpan barang tertentu dalam jumlah berbeda. Barang pulih sampai grows_up_to, ada yang cepat dan ada "
    "yang lambat."
)
_USEFUL_CARRY_LINE = (
    "- Kamu dapat membawa paling banyak carry_limit unit gabungan, termasuk alat.\n"
    "- Alat memakan satu tempat bawaan dan aus setelah 30 hari. Akibat alat yang kamu bawa tertulis di your_tools."
)
_SHARE_LINE = (
    "- present memuat individu lain di lokasimu, serta barang dan alat yang mereka bawa saat pengamatan. Mereka juga dapat "
    "melihat bawaanmu."
)
_SHARE_TEXTS = {
    "give": (
        "give: serahkan satu unit milikmu ke satu individu yang hadir di lokasimu, sebut target_id dan item. Bisa barang atau "
        "alat. Langsung masuk ke bawaannya. Gagal bila ia sudah pergi, sedang tidur, atau bawaannya penuh."
    ),
    "ask": (
        "ask: minta satu unit dari satu individu yang hadir di lokasimu, sebut target_id dan item. Ia melihatnya paling cepat "
        "besok di requests_from_others, dan boleh mengabaikannya."
    ),
}
_BUILD_LINE = (
    f"- Beberapa lokasi punya tempat bangunan, terlihat di site: jenisnya, manfaatnya bila jadi, bahan yang masih kurang, dan "
    f"jumlah yang dipasang tiap individu. Selama belum jadi, satu unit yang terpasang hilang setiap {SITE_LOSS_EVERY} hari. Bangunan "
    f"yang jadi berdiri {SITE_DAYS} hari, dan manfaatnya berlaku untuk siapa pun."
)
_BUILD_TEXT = (
    "build: pasang satu unit barang yang kamu bawa ke bangunan di lokasimu, sebut item. Hanya bahan yang masih kurang yang "
    "dapat dipasang."
)
_FILE_LINES = (
    f"- Kamu punya berkas pribadi yang hanya terlihat olehmu. {OWN_FILE} selalu terlihat, paling banyak {OWN_FILE_LIMIT} karakter. "
    f"Kamu boleh punya {OTHER_FILES} berkas lain berakhiran .md, masing-masing {FILE_LIMIT} karakter, dan hanya keterangannya "
    f"terlihat di your_files. Satu berkas paling banyak {FILE_LINES} baris. Baris tampil sebagai #nomor, hari ditulisnya, lalu isinya.\n"
    "- your_notes hanya memuat catatan terbaru. older_notes_not_shown menghitung catatan lamamu, yang tetap tersimpan."
)
_FILE_KEY = (
    f'- file_changes: daftar, boleh kosong, paling banyak {FILE_CHANGES} isi, tidak memakai giliran: '
    f'{{{{"op":"add","file":NAMA,"text":BARIS}}}}, {{{{"op":"change","line":NOMOR,"text":BARIS}}}}, '
    f'{{{{"op":"remove","line":NOMOR}}}}, {{{{"op":"open","file":NAMA}}}}, {{{{"op":"find","text":KATA}}}}. BARIS paling banyak '
    f"{LINE_LIMIT} karakter, KATA {QUERY_LIMIT}. add membuat berkasnya bila belum ada. open membuka satu berkas lain, find mencari "
    f"paling banyak {FOUND_NOTES} catatan lama. Hanya satu open atau find per jawaban, hasilnya di opened saat kamu ditanya lagi. "
    f"Yang ditolak tidak membatalkan jawabanmu, sebabnya di refused_file_changes."
)
_TIDY_LINES = (
    f"- Kamu punya berkas pribadi yang hanya terlihat olehmu. {OWN_FILE} selalu terlihat, paling banyak {OWN_FILE_LIMIT} karakter. "
    f"Kamu boleh punya {OTHER_FILES} berkas lain, namanya huruf, angka, - atau _ paling banyak 24 dan berakhiran .md, masing-masing "
    f"{FILE_LIMIT} karakter. your_files hanya memuat keterangannya dan awal baris terakhirnya. Satu berkas paling banyak {FILE_LINES} "
    f"baris. Tiap baris tampil dengan no, day ia ditulis, dan text.\n"
    f"- Sekitar {TIDY_EVERY} hari sekali, isi semua berkasmu terbuka di all_files. Pada hari itu kamu dapat membuat {TIDY_CHANGES} perubahan.\n"
    "- Dari tulisanmu, hanya tujuan, rencana dan berkas yang tersimpan untuk hari berikutnya. older_notes_not_shown menghitung "
    "catatan dari masa sebelum kamu punya berkas, yang tetap tersimpan."
)
_TIDY_KEY = (
    f'- file_changes: daftar, boleh kosong, paling banyak {FILE_CHANGES} isi, tidak memakai giliran: '
    f'{{{{"op":"add","file":NAMA,"text":BARIS}}}}, {{{{"op":"change","line":NO,"text":BARIS}}}}, '
    f'{{{{"op":"merge","lines":[NO,NO],"text":BARIS}}}}, {{{{"op":"remove","lines":[NO]}}}}, {{{{"op":"remove","file":NAMA}}}}, '
    f'{{{{"op":"remove","note":ID}}}}, {{{{"op":"open","file":NAMA}}}}, {{{{"op":"find","text":KATA}}}}. BARIS paling banyak '
    f"{LONG_LINE} karakter, KATA {QUERY_LIMIT}. add membuat berkasnya bila belum ada. merge mengganti beberapa baris dengan satu baris. "
    f"remove menghapus baris, satu berkas, atau satu catatan lama, dan yang dihapus tidak dapat kamu lihat lagi. open membuka satu "
    f"berkas lain, find mencari paling banyak {FOUND_NOTES} catatan lama. Hanya satu open atau find per jawaban, hasilnya di opened "
    f"saat kamu ditanya lagi. Yang ditolak tidak membatalkan jawabanmu, sebabnya di refused_file_changes."
)
_ONE_LINES = (
    f"- Kamu punya satu berkas pribadi, {OWN_FILE}, yang hanya terlihat olehmu dan selalu terlihat. Isinya paling banyak {ONE_FILE_LIMIT} "
    f"karakter dan {ONE_FILE_LINES} baris. Tiap baris tampil dengan no, day ia ditulis, dan text. Sekitar {TIDY_EVERY} hari sekali "
    f"kamu dapat membuat {TIDY_CHANGES} perubahan, tertulis di changes_allowed_today.\n"
    "- Dari tulisanmu, hanya tujuan, rencana dan berkas yang tersimpan untuk hari berikutnya. older_notes_not_shown menghitung "
    "catatan dari masa sebelum kamu punya berkas, yang tetap tersimpan."
)
_ONE_KEY = (
    f'- file_changes: daftar, boleh kosong, paling banyak {FILE_CHANGES} isi, tidak memakai giliran: '
    f'{{{{"op":"add","text":BARIS}}}}, {{{{"op":"change","line":NO,"text":BARIS}}}}, {{{{"op":"merge","lines":[NO,NO],"text":BARIS}}}}, '
    f'{{{{"op":"remove","lines":[NO]}}}}, {{{{"op":"remove","note":ID}}}}, {{{{"op":"find","text":KATA}}}}. BARIS paling banyak '
    f"{LONG_LINE} karakter, KATA {QUERY_LIMIT}. merge mengganti beberapa baris dengan satu baris. remove menghapus baris atau satu catatan "
    f"lama, dan yang dihapus tidak dapat kamu lihat lagi. find mencari paling banyak {FOUND_NOTES} catatan lama, sekali per jawaban, "
    f"hasilnya di opened saat kamu ditanya lagi. Yang ditolak tidak membatalkan jawabanmu, sebabnya di refused_file_changes."
)
_BOX_LINES = (
    f"- Kamu punya satu berkas pribadi, {OWN_FILE}, yang hanya terlihat olehmu dan selalu terlihat. Isinya paling banyak {ONE_FILE_LIMIT} "
    f"karakter dan {ONE_FILE_LINES} baris, terbagi dalam kotak bernama. Kamu yang menentukan kotaknya: name, limit atau jatah karakternya, "
    f"dan when_full. tolak berarti baris baru ditolak saat kotak penuh. lepas_tertua berarti baris di kotak itu yang paling lama tidak "
    f"ditulis ulang dihapus sampai tulisan barunya muat. Tiap baris tampil dengan no, day ia ditulis, dan text. Sekitar {TIDY_EVERY} hari "
    f"sekali kamu dapat membuat {TIDY_CHANGES} perubahan, tertulis di changes_allowed_today.\n"
    "- Dari tulisanmu, hanya tujuan, rencana dan berkas yang tersimpan untuk hari berikutnya. older_notes_not_shown menghitung "
    "catatan dari masa sebelum kamu punya berkas, yang tetap tersimpan."
)
_GUIDE_LINE = (
    f"- {GUIDE_FILE} memuat panduanmu sendiri tentang mengelola {OWN_FILE}, paling banyak {GUIDE_LIMIT} karakter. Isi awalnya sudah ada, dan "
    f"kamu boleh mengganti atau mengosongkannya. Isinya tampil pada hari dengan changes_allowed_today, saat {OWN_FILE} atau satu kotak "
    f"terisi {GUIDE_SHOWN_AT}%, dan sesudah perubahan berkasmu ditolak."
)
_BOX_KEY = (
    f'- file_changes: daftar, boleh kosong, paling banyak {FILE_CHANGES} isi, tidak memakai giliran: '
    f'{{{{"op":"add","box":KOTAK,"text":BARIS}}}}, {{{{"op":"change","line":NO,"text":BARIS}}}}, {{{{"op":"merge","lines":[NO,NO],"text":BARIS}}}}, '
    f'{{{{"op":"move","lines":[NO],"box":KOTAK}}}}, {{{{"op":"remove","lines":[NO]}}}}, {{{{"op":"remove","note":ID}}}}, {{{{"op":"find","text":KATA}}}}, '
    f'{{{{"op":"allocate","boxes":[{{{{"name":KOTAK,"limit":ANGKA,"when_full":PENUH}}}}]}}}}. BARIS paling banyak {LONG_LINE} karakter, KATA '
    f"{QUERY_LIMIT}, KOTAK 16 huruf kecil, angka, - atau _. PENUH berisi tolak atau lepas_tertua. merge mengganti beberapa baris dengan satu baris. move memindahkan baris ke kotak "
    f"lain. allocate mengganti seluruh susunan kotak, paling banyak {BOXES} kotak dengan jumlah limit paling banyak {ONE_FILE_LIMIT}. Tidak ada "
    f"baris yang hilang karenanya: baris dari kotak yang tidak disebut lagi pindah ke kotak pertama. remove menghapus baris atau satu catatan "
    f"lama, dan yang dihapus tidak dapat kamu lihat lagi. find mencari paling banyak {FOUND_NOTES} catatan lama, sekali per jawaban, "
    f"hasilnya di opened saat kamu ditanya lagi. Yang ditolak tidak membatalkan jawabanmu, sebabnya di refused_file_changes."
)
_GUIDED_KEY = _BOX_KEY.replace(
    "PENUH}}]}}.",
    f'PENUH}}}}]}}}}, {{{{"op":"guide","text":PANDUAN}}}}, {{{{"op":"open","file":"{GUIDE_FILE}"}}}}. guide mengganti seluruh isi '
    f"{GUIDE_FILE}, dan open menampilkannya saat kamu ditanya lagi.",
)
_TALK = (
    ('"check", "action", "goal_changes", "file_changes".', '"check", "action", "message", "goal_changes", "file_changes".'),
    ("berisi empat kunci, berurutan:", "berisi lima kunci, berurutan:"),
    (
        "\n- goal_changes: daftar",
        f'\n- message: null, atau {{{{"to":ID,"text":PESAN}}}} untuk satu individu yang hadir di lokasimu. Dikirim bersama tindakanmu tanpa '
        f"memakai giliran, dan dibaca paling cepat besok. PESAN paling banyak {SPEECH_LIMIT} karakter. Pesan yang ditolak tidak membatalkan "
        f"tindakanmu. your_last_message memuat pesan terakhirmu.\n- goal_changes: daftar",
    ),
    ("pada leave_mark paling banyak 160 karakter, pada say 240 karakter, pada tujuan 320 karakter.", "pada leave_mark paling banyak 160 karakter, pada tujuan 320 karakter."),
)
_TIDY_DAY = f"Ini seluruh isi berkas lainmu. Kamu boleh mengubah semua berkasmu atau membiarkannya, paling banyak {TIDY_CHANGES} perubahan hari ini."
_ONLY_FILES = (
    ("catatan milikmu serta", "berkas milikmu serta"),
    ("memperbarui tujuan atau catatanmu sendiri", "memperbarui tujuan atau berkasmu sendiri"),
    (
        "- your_notes hanya memuat catatan terbaru. older_notes_not_shown menghitung catatan lamamu, yang tetap tersimpan.",
        "- Dari tulisanmu, hanya tujuan, rencana dan berkas yang tersimpan untuk hari berikutnya. older_notes_not_shown menghitung catatan dari masa sebelum kamu punya berkas, yang tetap tersimpan.",
    ),
    ("berkas lain berakhiran .md,", "berkas lain, namanya huruf, angka, - atau _ paling banyak 24 dan berakhiran .md,"),
    ('berisi empat kunci: "action", "goal_changes", "memory_note", "file_changes".', 'berisi tiga kunci: "action", "goal_changes", "file_changes".'),
    ("pada tujuan atau catatan, berisi", "pada tujuan, berisi"),
    ("{limits}", "TEKS pada leave_mark paling banyak 160 karakter, pada say 240 karakter, pada tujuan 320 karakter. Bila satu TEKS melewati batasnya, seluruh keputusan tidak sah."),
)
_CHECKED = (
    ('berisi tiga kunci: "action", "goal_changes", "file_changes".', 'berisi empat kunci, berurutan: "check", "action", "goal_changes", "file_changes".'),
    (
        "- action: objek",
        "- check: teks paling banyak 300 karakter, ditulis paling dulu, berisi pemeriksaanmu sendiri atas pilihan itu.\n- action: objek",
    ),
)
_WARNED = (
    ("serta barang dan alat yang mereka bawa saat pengamatan.", "serta barang, alat dan sisa ruang bawaan mereka saat pengamatan."),
    (
        "cancel_plan, atau kamu membuat rencana baru.",
        "cancel_plan, atau kamu membuat rencana baru. Bila langkah hari ini tidak mungkin berhasil menurut yang kamu lihat, langkah itu belum "
        "dijalankan, kamu ditanya, dan plan_check memuat sebabnya.",
    ),
)
_BENEFITS = {
    "workshop": f"alat yang dibuat di lokasi ini bertahan {WORKSHOP_DAYS} hari, bukan {TOOL_DAYS}",
    "garden": "barang di lokasi ini pulih dua kali lebih cepat",
    "bridge": "jalur antara gimo dan osta menjadi jalur biasa",
}
_WIDE_TEXTS = {
    "observe": "observe: melihat isi semua lokasi tetangga hari ini. Hasilnya masuk ke places_you_know mulai besok.",
    "move": "move: pindah ke satu lokasi tetangga, sebut to dengan namanya. Jalur biasa bebas dilewati. Jalur kering memakai satu water milikmu.",
}
_WATER_WAY = " Jalur air tidak bisa dilewati begitu saja."
_USEFUL_TEXTS = {
    "take": "take: ambil satu unit dari lokasimu, sebut item. Bisa barang atau alat yang ada di sana. Gagal bila room_left nol.",
    "drop": "drop: taruh satu unit milikmu di lokasimu, sebut item. Bisa barang atau alat. Dapat diambil siapa pun mulai besok.",
    "combine": (
        "combine: gabungkan dua unit barang yang kamu bawa, sebut items berisi dua nama barang, boleh sama. Sebagian gabungan "
        "menghasilkan satu alat dan memakai kedua unit itu. Gabungan lain tidak menghasilkan apa-apa dan tidak memakai barang. "
        "combinations_you_tried memuat yang pernah kamu coba."
    ),
}
_USEFUL_STEPS = _TEXTS[PLAN_PROMPT]["set_plan"].replace(
    "hanya observe, no_op, move, take dan drop.", "hanya observe, no_op, move, take, drop dan combine."
)
_TEXTS[WIDE_PROMPT] = _TEXTS[PLAN_PROMPT] | _WIDE_TEXTS
_TEXTS[USEFUL_PROMPT] = _TEXTS[PLAN_PROMPT] | _USEFUL_TEXTS | {"set_plan": _USEFUL_STEPS}
_TEXTS[WIDE_USEFUL_PROMPT] = _TEXTS[USEFUL_PROMPT] | _WIDE_TEXTS | {"move": _WIDE_TEXTS["move"] + _WATER_WAY}
_SHARE_STEPS = _USEFUL_STEPS.replace("take, drop dan combine.", "take, drop, combine dan give.").replace(
    "saat itu terjadi.", "saat itu terjadi. message_received juga menyala bila ada permintaan barang."
)
_TEXTS[SHARE_PROMPT] = _TEXTS[WIDE_USEFUL_PROMPT] | _SHARE_TEXTS | {"set_plan": _SHARE_STEPS}
_BUILD_STEPS = _SHARE_STEPS.replace("combine dan give.", "combine, give dan build.")
_TEXTS[BUILD_PROMPT] = _TEXTS[SHARE_PROMPT] | {"build": _BUILD_TEXT, "set_plan": _BUILD_STEPS}
_TEXTS |= dict.fromkeys(NEW_PROMPTS[NEW_PROMPTS.index(FILE_PROMPT) :], _TEXTS[BUILD_PROMPT])
_GUIDED_LIMITS = (
    _LIMITS["natural-3"] + " Bila satu TEKS melewati batasnya, seluruh keputusan tidak sah."
)
_NOTE_LINE = (
    '- memory_note: null, {{"op":"write","text":TEKS}}, {{"op":"correct","note_id":ID,"text":TEKS}}, '
    'atau {{"op":"retract","note_id":ID}}.'
)
_GUIDED_NOTE_LINE = _NOTE_LINE + " Panjang TEKS catatan yang disarankan paling banyak 160 karakter. Batasnya 320 karakter."
_DECAY = (
    "\n- Setiap pagi, setelah pemulihan, satu pasangan lokasi dan jenis barang diundi. Bila pasangan itu masih "
    "menyimpan barang dari kemarin, satu unitnya hilang. Barang yang baru tersedia pagi itu dan barang bawaan tidak hilang."
)
_NEW_DECAY = (
    "\n- Setiap pagi, satu unit barang yang tergeletak sejak kemarin di salah satu lokasi hilang. Lokasi dan jenisnya diundi. "
    "Barang bawaan tidak hilang."
)
_EFFECTS = {
    "basket": "kamu dapat membawa sampai 7 unit",
    "raft": "kamu dapat melewati jalur air",
    "tool": "take mengambil dua unit sekaligus bila tersedia dan muat",
}
_JAR = {True: "jalur kering tidak memakai water milikmu", False: "pindah dua lokasi tidak memakai water milikmu"}
_ENERGY = (
    "- energy_left adalah energi saat pengamatan. Setiap keputusan baru memakai energi, termasuk keputusan untuk tidur. "
    "Selama tidur dan saat langkah rencana berjalan otomatis tidak ada biaya keputusan baru.\n"
    "- Satu siklus berlangsung 30 hari nyata. Saat berganti siklus, sisa energi menjadi tabungan masing-masing, "
    "maksimal sepersepuluh batas energi dunia per individu. Setelah tabungan disisihkan, sisa anggaran dibagi rata "
    "dan diberikan bertahap setiap 24 jam nyata sejak awal siklus. Batas bersama tetap berlaku."
)


def max_output(version: str) -> int:
    return CHECKED_MAX_OUTPUT if RULES_OF_PROMPT[version] in CHECK_RULES else NATURAL_MAX_OUTPUT


def action_kinds(version: str) -> tuple[str, ...]:
    """Daftar ini ikut diundi menjadi urutan opsi, jadi daftar versi lama tidak boleh bertambah."""
    rules = RULES_OF_PROMPT[version]
    if rules in TALK_RULES:
        return TALK_ACTION_KINDS
    if rules in BUILD_RULES:
        return BUILD_ACTION_KINDS
    if rules in SHARE_RULES:
        return SHARE_ACTION_KINDS
    if rules in USEFUL_RULES:
        return USEFUL_ACTION_KINDS
    return PLAN_ACTION_KINDS if rules in KEEP_PLAN_RULES else ACTION_KINDS


def option_list(order: str, seed: int, obs: NaturalObservation, version: str = NATURAL_PROMPT) -> list[str]:
    kinds = action_kinds(version)
    if order == "undi":
        return SplitMix64.from_seed(seed, f"opsi:{obs.agent_id}:{obs.day}").shuffled(kinds)
    return list(kinds if order == "baku" else reversed(kinds))


def _plan_status(plan: StandingPlan, day: int) -> dict[str, Any]:
    left = [s.model_dump(mode="json") for s in plan.steps[plan.position :]]
    waiting = plan.review_after is not None and not plan.asked and plan.review_after <= len(plan.steps)
    return {
        "id": plan.plan_id,
        "next_step": left[0],
        "steps_left": left,
        "steps_done": plan.position,
        "last_day": day + len(left) - 1,
        "ask_me_on": plan.review_on,
        "ask_me_after_more_steps": max(0, plan.review_after - plan.position) if waiting else None,
    }


def _visible(obs: NaturalObservation, version: str) -> dict[str, Any]:
    plan, ended = obs.plan, obs.last_plan
    keeps = RULES_OF_PROMPT[version] in KEEP_PLAN_RULES
    room = {} if version == "alam-id-1" else {"room_left": CARRY_LIMIT - sum(obs.carrying.values())}
    return {
        "day": obs.day,
        "you": obs.agent_id,
        "place": {
            "id": obs.place_id,
            "stock": obs.stock,
            "capacity": obs.capacity,
            "neighbours": obs.neighbours,
            "present": [{"id": s.id, "resting": s.resting} for s in obs.present],
        },
        "carrying": obs.carrying,
        **room,
        "energy_left": obs.energy_ae,
        "marks_from_others_or_you": [{"id": m.mark_id, "from": m.author, "day": m.day, "text": m.text} for m in obs.marks],
        "messages_from_others": [
            {"id": m.message_id, "from": m.sender, "day": m.day, "text": m.text} for m in obs.messages
        ],
        "your_goals": [
            {"id": g.goal_id, "revision": g.now.revision, "status": g.now.status, "text": g.now.text} for g in obs.goals
        ],
        "your_notes": [{"id": n.note_id, "day": n.now.day, "text": n.now.text} for n in obs.notes],
        "what_happened_to_you": [
            {"id": f.event_id, "day": f.day, "action": f.action, "status": f.status, "reason": f.reason} for f in obs.facts
        ],
        "your_plan": plan
        and _plan_status(plan, obs.day)
        if keeps
        else plan
        and {
            "id": plan.plan_id,
            "steps_left": [s.model_dump(mode="json") for s in plan.steps[plan.position :]],
            "last_day": plan.end_day,
        },
        **(
            {
                "last_plan": ended
                and {"id": ended.plan_id, "ended_on": ended.day, "how": ended.how, "steps_done": ended.steps_done, "steps_total": ended.steps_total}
            }
            if keeps
            else {}
        ),
        "why_now": obs.why_now,
    }


def _site_facts(site: Site) -> dict[str, Any]:
    facts: dict[str, Any] = {"kind": site.kind, "benefit": _BENEFITS[site.kind]}
    if site.stands_until is not None:
        return {**facts, "done": True, "stands_until": site.stands_until, "placed_by": site.placed_by}
    missing = {item: need - site.placed[item] for item, need in site.needs.items() if need > site.placed[item]}
    placed = {item: qty for item, qty in site.placed.items() if qty}
    return {**facts, "done": False, "still_needed": missing, "placed": placed, "placed_by": site.placed_by}


def _lines(lines: list[Any]) -> list[str]:
    return [f"#{line.number} h{line.day} {line.text}" for line in lines]


def _rows(lines: list[Any]) -> list[dict[str, Any]]:
    return [{"no": line.number, "day": line.day, "text": line.text} for line in lines]


def _tidy_facts(desk: DeskView) -> dict[str, Any]:
    facts = _desk_facts(desk)
    facts[OWN_FILE]["lines"] = _rows(desk.lines)
    facts["your_files"] = [
        {"name": f.name, "size": f"{f.used}/{FILE_LIMIT}", "changed_on": f.changed, "opened_on": f.opened, "last_line": f.last and _rows([f.last])[0]}
        for f in desk.files
    ]
    if desk.opened and desk.opened.kind == "open":
        facts["opened"]["lines"] = _rows(desk.opened.lines)
    if desk.whole is not None:
        facts["all_files"] = {"about": _TIDY_DAY, "files": {name: _rows(lines) for name, lines in desk.whole.items()}}
    return facts


def _one_facts(desk: DeskView) -> dict[str, Any]:
    looked = desk.opened
    return {
        OWN_FILE: {
            "size": f"{desk.used}/{ONE_FILE_LIMIT}", "lines": _rows(desk.lines), **({"changes_allowed_today": TIDY_CHANGES} if desk.whole is not None else {})
        },
        "opened": looked and {"find": looked.what, "notes": [{"id": n.note_id, "day": n.now.day, "text": n.now.text} for n in looked.notes]},
        "refused_file_changes": [{"day": r.day, "op": r.op, "reason": r.reason} for r in desk.refused],
        "older_notes_not_shown": desk.notes_hidden,
    }


def _box_facts(desk: DeskView) -> dict[str, Any]:
    facts, rows = _one_facts(desk), {line.number: line for line in desk.lines}
    own = facts[OWN_FILE]
    del own["lines"]
    own["boxes"] = [
        {"name": box.name, "size": f"{box.used}/{box.limit}", "when_full": box.when_full, "lines": _rows([rows[n] for n in box.numbers])}
        for box in desk.boxes
    ]
    if desk.guide_used is not None:
        text = {} if desk.guide is None else {"text": desk.guide}
        facts[GUIDE_FILE] = {"size": f"{desk.guide_used}/{GUIDE_LIMIT}", "changed_on": desk.guide_changed, **text}
    return facts


def _desk_facts(desk: DeskView) -> dict[str, Any]:
    looked = desk.opened
    found = looked and {
        looked.kind: looked.what,
        **({"lines": _lines(looked.lines)} if looked.kind == "open" else {"notes": [{"id": n.note_id, "day": n.now.day, "text": n.now.text} for n in looked.notes]}),
    }
    return {
        OWN_FILE: {"size": f"{desk.used}/{OWN_FILE_LIMIT}", "lines": _lines(desk.lines)},
        "your_files": [{"name": f.name, "size": f"{f.used}/{FILE_LIMIT}", "changed_on": f.changed} for f in desk.files],
        "opened": found,
        "refused_file_changes": [{"day": r.day, "op": r.op, "reason": r.reason} for r in desk.refused],
        "older_notes_not_shown": desk.notes_hidden,
    }


_FILE_FACTS = ((BOX_RULES, _box_facts), (TALK_RULES, _one_facts), (TIDY_RULES, _tidy_facts), (FILE_RULES, _desk_facts))
_FILE_TEXTS = (
    (GUIDE_RULES, (f"{_BOX_LINES}\n{_GUIDE_LINE}", _GUIDED_KEY)),
    (BOX_RULES, (_BOX_LINES, _BOX_KEY)),
    (TALK_RULES, (_ONE_LINES, _ONE_KEY)),
    (TIDY_RULES, (_TIDY_LINES, _TIDY_KEY)),
    (FILE_RULES, (_FILE_LINES, _FILE_KEY)),
)
_EDITS = ((ONLY_FILE_RULES, _ONLY_FILES), (CHECK_RULES, _CHECKED), (WARN_RULES, _WARNED), (TALK_RULES, _TALK))


def _newest(rules: str, table: tuple[tuple[frozenset[str], Any], ...]) -> Any:
    """Tabel diurutkan dari aturan terbaru. Versi baru cukup menambah satu baris di atas."""
    return next(value for family, value in table if rules in family)


def _wide_facts(obs: NaturalObservation, seed: int, place: dict[str, Any]) -> dict[str, Any]:
    names = SplitMix64.from_seed(seed, f"jalur:{obs.agent_id}:{obs.day}").shuffled(sorted(obs.neighbours))
    place["neighbours"] = {name: obs.neighbours[name] for name in names}
    known = [
        {"id": k.place_id, "seen_on": k.day, "stock": k.stock, **({"neighbours": k.paths} if k.paths else {}), **({"site": k.site} if k.site else {})}
        for k in obs.known_places
    ]
    return {"places_you_know": known}


def _useful_facts(obs: NaturalObservation, wide: bool, room: dict[str, int], place: dict[str, Any]) -> dict[str, Any]:
    del place["capacity"]
    place |= {"grows_up_to": room, "tools": [t.kind for t in obs.tools_here]}
    effects = _EFFECTS | {"jar": _JAR[wide]}
    return {
        "your_tools": [{"kind": t.kind, "effect": effects[t.kind], "last_day": t.last_day} for t in obs.tools],
        "combinations_you_tried": [{"items": pair.split("+"), "result": made} for pair, made in list(obs.tried.items())[-TRIED_SHOWN:]],
        "carry_limit": obs.carry_limit,
        "room_left": max(0, obs.carry_limit - sum(obs.carrying.values()) - len(obs.tools)),
    }


def _room_of(friend: Seen) -> int:
    limit = BASKET_LIMIT if "basket" in friend.tools else CARRY_LIMIT
    return max(0, limit - sum(friend.carrying.values()) - len(friend.tools))


def _shared_facts(obs: NaturalObservation, rules: str, place: dict[str, Any]) -> dict[str, Any]:
    warns = rules in WARN_RULES
    place["present"] = [
        {"id": s.id, "resting": s.resting, "carrying": s.carrying, "tools": s.tools, **({"room_left": _room_of(s)} if warns else {})}
        for s in obs.present
    ]
    if rules in BUILD_RULES:
        place["site"] = obs.site and _site_facts(obs.site)
    found: dict[str, Any] = {"requests_from_others": [{"id": r.request_id, "from": r.sender, "day": r.day, "item": r.item} for r in obs.requests]}
    return found | ({"plan_check": obs.plan_check and obs.plan_check.model_dump(mode="json")} if warns else {})


def _new_facts(obs: NaturalObservation, version: str, seed: int, seen: dict[str, Any]) -> dict[str, Any]:
    """Menambah yang hanya ada di dunia baru. Barang yang belum pernah terlihat tidak boleh disebut, juga dengan angka nol.

    Urutan kuncinya ikut menentukan isi permintaan, jadi bagian baru selalu ditambahkan di belakang."""
    rules, place = RULES_OF_PROMPT[version], dict(seen["place"])
    wide = rules in WIDE_RULES
    room = {thing: qty for thing, qty in obs.capacity.items() if qty}
    place["stock"] = {thing: qty for thing, qty in obs.stock.items() if qty or thing in room}
    found = {**seen, "place": place, "carrying": {thing: qty for thing, qty in obs.carrying.items() if qty}}
    details = {f.event_id: f.what for f in obs.facts}
    found["what_happened_to_you"] = [{**f, "what": details[f["id"]]} for f in seen["what_happened_to_you"]]
    if wide:
        found |= _wide_facts(obs, seed, place)
    if rules in USEFUL_RULES:
        found |= _useful_facts(obs, wide, room, place)
    else:
        place["capacity"] = room
    if rules in SHARE_RULES:
        found |= _shared_facts(obs, rules, place)
    if rules in FILE_RULES:
        found |= _newest(rules, _FILE_FACTS)(obs.desk)
    if rules in TALK_RULES:
        found["your_last_message"] = obs.last_said and obs.last_said.model_dump(mode="json")
    if rules in ONLY_FILE_RULES:
        del found["your_notes"]
    return found


def _new_world(base: str, version: str) -> str:
    rules = RULES_OF_PROMPT[version]
    wide, useful = rules in WIDE_RULES, rules in USEFUL_RULES
    stock = _USEFUL_STOCK_LINE if useful else _WIDE_STOCK_LINE
    ring = "- Ada lima lokasi yang tersambung melingkar."
    base = base.replace(_PLACES_LINE, f"{_WIDE_LINE if wide else ring}\n{stock}")
    lines = f"{_USEFUL_CARRY_LINE}\n{_SHARE_LINE}" if rules in SHARE_RULES else _USEFUL_CARRY_LINE
    if rules in BUILD_RULES:
        lines = lines.replace("aus setelah 30 hari.", "aus setelah 30 hari, kecuali tertulis lain.") + f"\n{_BUILD_LINE}"
    if rules in FILE_RULES:
        about, key = _newest(rules, _FILE_TEXTS)
        lines += f"\n{about}"
        base = base.replace('berisi tiga kunci: "action", "goal_changes", "memory_note".', 'berisi empat kunci: "action", "goal_changes", "memory_note", "file_changes".')
        base = base.replace("\n- sources boleh ditambahkan", f"\n{key}\n- sources boleh ditambahkan")
    base = base.replace(_CARRY_LINE, lines) if useful else base
    if rules in ONLY_FILE_RULES:
        base = base.replace(f"{_GUIDED_NOTE_LINE}\n", "")
    for old, new in (edit for family, edits in _EDITS if rules in family for edit in edits):
        base = base.replace(old, new)
    return base


def build_natural_messages(
    obs: NaturalObservation, option_order: str = "baku", version: str = NATURAL_PROMPT, seed: int = 0
) -> list[dict[str, str]]:
    if version not in RULES_OF_PROMPT:
        raise ValueError(f"prompt {version} tidak dikenal, pilihannya {', '.join(NATURAL_PROMPTS)}")
    actions = "\n".join(f"- {_TEXTS[version][kind]}" for kind in option_list(option_order, seed, obs, version))
    guided, new = version in (GUIDED_PROMPT, BOTH_PROMPT, PLAN_PROMPT, *NEW_PROMPTS), version in NEW_PROMPTS
    base = _BASE.replace(_NOTE_LINE, _GUIDED_NOTE_LINE) if guided else _BASE
    if RULES_OF_PROMPT[version] in KEEP_PLAN_RULES:
        base = base.replace(_PLAN_ENDS_LINE, _PLAN_KEPT_LINE)
    if new:
        base = _new_world(base, version)
    world = _NEW_DECAY if new else _DECAY if RULES_OF_PROMPT[version] in DECAY_RULES else ""
    system = base.format(
        carry=CARRY_LIMIT, actions=actions,
        limits=_GUIDED_LIMITS if guided else _LIMITS[RULES_OF_PROMPT[version]],
        energy=(f"\n{_ENERGY}" if version in SAVINGS_PROMPTS else "") + world,
    )
    seen = _visible(obs, version)
    if new:
        seen = _new_facts(obs, version, seed, seen)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(seen, ensure_ascii=False, separators=(",", ":"))},
    ]


def carried_ids(body: bytes) -> list[str]:
    data = json.loads(json.loads(body)["messages"][-1]["content"])
    lists = ("marks_from_others_or_you", "messages_from_others", "your_goals", "your_notes", "what_happened_to_you")
    found = [entry["id"] for name in lists for entry in data.get(name, [])] + [r["id"] for r in data.get("requests_from_others", [])]
    if OWN_FILE in data:
        looked = data["opened"] or {}
        own = [row for box in data[OWN_FILE].get("boxes", [data[OWN_FILE]]) for row in box["lines"]]
        rows = [*own, *looked.get("lines", []), *(f["last_line"] for f in data.get("your_files", []) if f.get("last_line"))]
        rows += [row for lines in data.get("all_files", {}).get("files", {}).values() for row in lines]
        rows = list(dict.fromkeys((row["no"], row["day"]) if isinstance(row, dict) else LINE.match(row).groups() for row in rows))
        found += [f"{data['you']}-b{int(number):04d}@{day}" for number, day in rows] + [n["id"] for n in looked.get("notes", [])]
    return [*found, data["your_plan"]["id"]] if data["your_plan"] else found

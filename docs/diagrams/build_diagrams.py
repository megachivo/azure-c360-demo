#!/usr/bin/env python3
"""Build the workshop diagrams (SVG + PNG) into docs/images/.

Hand-laid-out SVG using the official Azure / Databricks icons that ship with the
`diagrams` Python package (pip install diagrams). PNGs are rendered with rsvg-convert
(brew install librsvg).

    python3 docs/diagrams/build_diagrams.py
"""
import base64
import os
import subprocess
from html import escape

import diagrams  # only used to locate the bundled icon PNGs

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "images")
ICONS = os.path.join(os.path.dirname(diagrams.__file__), "..", "resources")
W, H = 1600, 900

# ---------------------------------------------------------------- palette ---
NAVY, LAVA, AZURE = "#1B3139", "#FF3621", "#0078D4"
GRAY, LGRAY, MGRAY = "#5A6B7B", "#F4F6F8", "#DCE1E6"
LAZ, LLAVA = "#EAF4FC", "#FFF1EE"
GREEN, LGREEN, AMBER = "#00A972", "#E6F7F1", "#B7791F"
BRONZE, SILVER, GOLD = "#B8733A", "#7D8C99", "#C9A227"
FONT = "Helvetica Neue, Helvetica, Arial, sans-serif"

ICON = {
    "adls": "azure/storage/data-lake-storage.png",
    "eh": "azure/analytics/event-hubs.png",
    "sql": "azure/database/sql-databases.png",
    "kv": "azure/security/key-vaults.png",
    "mi": "azure/identity/managed-identities.png",
    "pe": "azure/network/private-endpoint.png",
    "eg": "azure/integration/event-grid-topics.png",
    "queue": "azure/storage/queues-storage.png",
    "dbx": "azure/analytics/databricks.png",
    "vnet": "azure/networking/virtual-networks.png",
    "dns": "azure/network/dns-private-zones.png",
    "tf": "onprem/iac/terraform.png",
    "gh": "onprem/vcs/github.png",
}
_cache = {}


def icon(key, x, y, size=56):
    if key not in _cache:
        with open(os.path.join(ICONS, ICON[key]), "rb") as fh:
            _cache[key] = base64.b64encode(fh.read()).decode()
    return (f'<image x="{x}" y="{y}" width="{size}" height="{size}" '
            f'href="data:image/png;base64,{_cache[key]}" preserveAspectRatio="xMidYMid meet"/>')


# -------------------------------------------------------------- primitives ---
def text(x, y, s, size=16, weight="400", color=NAVY, anchor="start", lh=1.25, italic=False):
    lines = s.split("\n")
    style = ' font-style="italic"' if italic else ""
    out = [f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
           f'fill="{color}" text-anchor="{anchor}"{style}>']
    for i, ln in enumerate(lines):
        dy = 0 if i == 0 else size * lh
        out.append(f'<tspan x="{x}" dy="{dy}">{escape(ln)}</tspan>')
    out.append("</text>")
    return "".join(out)


def mono(x, y, s, size=13, color=NAVY, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-family="Menlo, Consolas, monospace" font-size="{size}" '
            f'fill="{color}" text-anchor="{anchor}" xml:space="preserve">{escape(s)}</text>')


def rect(x, y, w, h, fill="white", stroke=MGRAY, sw=1.5, rx=14, shadow=False, dash=None):
    f = ' filter="url(#shadow)"' if shadow else ""
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{sw}"{d}{f}/>')


def tw(s, size):  # rough text width
    return len(s) * size * 0.56


def pill(x, y, s, color=LAVA, fill=None, size=12, anchor="start"):
    w = tw(s, size) + 18
    x0 = x - w / 2 if anchor == "middle" else x
    fill = fill or color
    fg = "white" if fill == color else color
    return (rect(x0, y - size - 4, w, size + 11, fill=fill, stroke=color, sw=1.2, rx=(size + 11) / 2)
            + text(x0 + w / 2, y + 1, s, size=size, weight="700", color=fg, anchor="middle"))


def badge(cx, cy, n, color=LAVA, r=17):
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"/>'
            + text(cx, cy + 6, str(n), size=17, weight="700", color="white", anchor="middle"))


def arrow(pts, color=NAVY, sw=2.2, dash=None, label=None, lpos=0.5, lsize=12, curved=False, ldx=0, ldy=0):
    mk = {NAVY: "a-navy", LAVA: "a-lava", AZURE: "a-azure", GRAY: "a-gray", GREEN: "a-green"}.get(color, "a-navy")
    d = f' stroke-dasharray="{dash}"' if dash else ""
    if curved and len(pts) == 2:
        (x1, y1), (x2, y2) = pts
        mx = (x1 + x2) / 2
        path = f"M{x1},{y1} C{mx},{y1} {mx},{y2} {x2},{y2}"
    else:
        path = "M" + " L".join(f"{x},{y}" for x, y in pts)
    out = (f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{sw}"{d} '
           f'marker-end="url(#{mk})" stroke-linecap="round" stroke-linejoin="round"/>')
    if label:
        # label at fraction along the first segment set
        segs = list(zip(pts[:-1], pts[1:]))
        lens = [((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in segs]
        target, acc = sum(lens) * lpos, 0
        for (a, b), ln in zip(segs, lens):
            if acc + ln >= target:
                t = (target - acc) / ln if ln else 0
                lx, ly = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                break
            acc += ln
        lx, ly = lx + ldx, ly + ldy
        w = tw(label, lsize) + 14
        out += (rect(lx - w / 2, ly - lsize + 1, w, lsize + 9, fill="white", stroke=color, sw=1, rx=6)
                + text(lx, ly + 3, label, size=lsize, weight="600", color=color, anchor="middle"))
    return out


def card(x, y, w, h, title, sub=None, ico=None, accent=NAVY, fill="white", isz=48, tsize=16, ssize=12.5):
    out = rect(x, y, w, h, fill=fill, stroke=accent, sw=1.6, shadow=True)
    tx = x + 16
    if ico:
        out += icon(ico, x + 12, y + (h - isz) / 2, isz)
        tx = x + 20 + isz
    ty = y + h / 2 - (6 if sub else -6) - (ssize * 0.6 * (sub.count("\n")) if sub else 0)
    out += text(tx, ty, title, size=tsize, weight="700", color=NAVY)
    if sub:
        out += text(tx, ty + tsize + 4, sub, size=ssize, color=GRAY)
    return out


def table_card(x, y, w, h, name, kind, color, note=None):
    out = rect(x, y, w, h, fill="white", stroke=color, sw=1.8, shadow=True)
    out += f'<rect x="{x}" y="{y}" width="8" height="{h}" rx="4" fill="{color}"/>'
    out += text(x + 20, y + 26, name, size=15, weight="700")
    out += text(x + 20, y + 45, kind, size=12, color=GRAY)
    if note:
        out += text(x + 20, y + 64, note, size=11.5, color=color, weight="600")
    return out


def zone(x, y, w, h, label, color, fill):
    return (rect(x, y, w, h, fill=fill, stroke=color, sw=2, rx=20)
            + text(x + 20, y + 30, label, size=15, weight="700", color=color))


def frame(title, subtitle, body, name):
    defs = f"""
<defs>
  <filter id="shadow" x="-10%" y="-10%" width="130%" height="140%">
    <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#1B3139" flood-opacity="0.12"/>
  </filter>
  {''.join(f'<marker id="{n}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for n, c in [("a-navy", NAVY), ("a-lava", LAVA), ("a-azure", AZURE), ("a-gray", GRAY), ("a-green", GREEN)])}
</defs>"""
    head = (f'<rect width="{W}" height="{H}" fill="white"/>'
            f'<rect x="0" y="0" width="{W}" height="6" fill="{LAVA}"/>'
            + text(48, 62, title, size=32, weight="700")
            + text(48, 94, subtitle, size=17, color=GRAY)
            + text(W - 48, H - 22, "Retail C360 on Azure · Databricks workshop", size=12, color=GRAY, anchor="end"))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
           f"{defs}{head}{body}</svg>")
    os.makedirs(OUT, exist_ok=True)
    sp = os.path.join(OUT, f"{name}.svg")
    with open(sp, "w") as fh:
        fh.write(svg)
    subprocess.run(["rsvg-convert", "-z", "1.5", "-o", os.path.join(OUT, f"{name}.png"), sp], check=True)
    print("built", name)


# ============================================================== diagrams ====
def d01_architecture():
    b = ""
    b += zone(36, 128, 250, 560, "Source systems", GRAY, LGRAY)
    b += zone(316, 128, 520, 700, "Customer Azure subscription", AZURE, LAZ)
    b += zone(866, 128, 500, 700, "Azure Databricks · Unity Catalog", LAVA, LLAVA)
    b += zone(1396, 128, 168, 560, "Consume", NAVY, LGRAY)
    rows = [200, 360, 520]
    srcs = [("CRM", "customer exports\n(JSON files)"), ("ERP", "orders\n(OLTP database)"), ("Web & mobile app", "clickstream\nevents")]
    for (t, s), y in zip(srcs, rows):
        b += card(56, y, 210, 104, t, s, accent=GRAY)
    az = [("ADLS Gen2", "landing/crm/users", "adls"), ("Azure SQL DB", "erp.dbo.orders", "sql"), ("Event Hubs", "app-events · Kafka :9093", "eh")]
    for (t, s, i), y in zip(az, rows):
        b += card(340, y, 250, 104, t, s, ico=i, accent=AZURE)
    b += card(616, rows[0], 196, 104, "Event Grid", "+ managed queue", ico="eg", accent=AZURE, isz=40, tsize=15)
    b += card(616, rows[1], 196, 104, "Private", "endpoint", ico="pe", accent=AZURE, isz=40, tsize=15)
    # Azure bottom row
    b += card(340, 690, 150, 104, "Key Vault", "secrets", ico="kv", accent=AZURE, isz=38, tsize=14, ssize=12)
    b += card(500, 690, 160, 104, "Access", "Connector (MI)", ico="mi", accent=AZURE, isz=38, tsize=14, ssize=12)
    b += card(670, 690, 150, 104, "ADLS Gen2", "lakehouse\n(Delta)", ico="adls", accent=AZURE, isz=38, tsize=14, ssize=12)
    # Databricks
    b += rect(886, 176, 460, 452, fill="white", stroke=LAVA, sw=1.5, rx=16, dash="6 5")
    b += text(904, 202, "Lakeflow Declarative Pipeline", size=14, weight="700", color=LAVA)
    ing = [("Auto Loader", "file events"), ("Federation", "foreign catalog"), ("Kafka stream", "dedup on event_id")]
    for (t, s), y in zip(ing, rows):
        b += card(904, y + 10, 190, 84, t, s, ico="dbx", accent=LAVA, isz=36, tsize=15)
    b += table_card(1124, 232, 204, 120, "silver", "churn_users\nchurn_orders", SILVER)
    b += text(1144, 297, "", size=1)
    b += table_card(1124, 418, 204, 150, "gold", "churn_features", GOLD, "one row per customer")
    b += rect(886, 650, 460, 160, fill="white", stroke=LAVA, sw=1.5, rx=16)
    b += text(904, 678, "Unity Catalog", size=14, weight="700", color=LAVA)
    for i, (t, s) in enumerate([("storage credential", "→ Access Connector"), ("external locations", "+ file events"),
                                ("secret scope", "→ Key Vault"), ("connection + foreign", "catalog → Azure SQL")]):
        cx, cy = 904 + (i % 2) * 222, 694 + (i // 2) * 56
        b += rect(cx, cy, 210, 48, fill=LLAVA, stroke=LAVA, sw=1, rx=10)
        b += text(cx + 12, cy + 21, t, size=13, weight="700") + text(cx + 12, cy + 38, s, size=11.5, color=GRAY)
    for i, t in enumerate(["ML churn model", "AI/BI dashboard", "Genie"]):
        b += card(1412, 200 + i * 160, 136, 104, t, None, accent=NAVY, tsize=14)
    # arrows
    for y in rows:
        b += arrow([(266, y + 52), (340, y + 52)], GRAY)
    b += arrow([(590, rows[0] + 52), (616, rows[0] + 52)], AZURE)
    b += arrow([(812, rows[0] + 52), (904, rows[0] + 52)], LAVA, label="new files", lpos=0.5, ldy=-18)
    b += arrow([(590, rows[1] + 52), (616, rows[1] + 52)], AZURE)
    b += arrow([(812, rows[1] + 52), (904, rows[1] + 52)], LAVA, label="Private Link", ldy=-18)
    b += arrow([(590, rows[2] + 52), (904, rows[2] + 52)], LAVA, label="SASL_SSL", lpos=0.62, ldy=-18)
    b += arrow([(1094, rows[0] + 52), (1124, 292)], NAVY, curved=True)
    b += arrow([(1094, rows[1] + 52), (1124, 300)], NAVY, curved=True)
    b += arrow([(1094, rows[2] + 52), (1124, 492)], NAVY, curved=True)
    b += arrow([(1226, 352), (1226, 418)], NAVY)
    b += arrow([(1328, 493), (1412, 252)], NAVY, curved=True)
    b += arrow([(1328, 493), (1412, 412)], NAVY, curved=True)
    b += arrow([(1328, 493), (1412, 572)], NAVY, curved=True)
    b += arrow([(1226, 568), (1226, 639), (851, 639), (851, 742), (822, 742)], AZURE, dash="7 5", label="Delta tables in your ADLS", lpos=0.33)
    frame("End-to-end architecture",
          "The dbdemos C360 churn use case, with every source living in a real Azure service", b, "01_architecture")


def d02_connectivity():
    b = ""
    lanes = [
        ("ADLS Gen2", "files + lakehouse storage", "adls",
         [("Access Connector", "managed identity · RBAC"), ("Storage credential", "UC securable"), ("External location", "abfss://… + file events")],
         ("Volume · catalog storage", "governed paths & tables")),
        ("Key Vault", "secrets", "kv",
         [("RBAC role", "AzureDatabricks app =\nKey Vault Secrets User"), ("KV-backed scope", "c360-kv")],
         ("dbutils.secrets.get()", "values shown as [REDACTED]")),
        ("Azure SQL DB", "ERP database", "sql",
         [("Private endpoint", "workspace VNet / NCC"), ("UC connection", "type SQLSERVER"), ("Foreign catalog", "azsql_erp")],
         ("SELECT … FROM azsql_erp", "query pushdown, no copy")),
        ("Event Hubs", "Kafka endpoint", "eh",
         [("Kafka :9093", "SASL_SSL · PLAIN"), ("Connection string", "from Key Vault scope")],
         ('readStream("kafka")', "checkpointed offsets")),
    ]
    y0, lh = 140, 178
    for i, (t, s, ic, steps, (rt, rs)) in enumerate(lanes):
        y = y0 + i * lh
        b += rect(36, y, W - 72, lh - 22, fill=LGRAY if i % 2 == 0 else "white", stroke=MGRAY, sw=1, rx=16)
        b += card(56, y + 22, 250, 112, t, s, ico=ic, accent=AZURE)
        n = len(steps)
        span = 1530 - 340 - 300
        sw_ = (span - (n - 1) * 36) / n
        x = 350
        prev = 306
        for st, ss in steps:
            b += arrow([(prev, y + 78), (x, y + 78)], NAVY)
            b += rect(x, y + 34, sw_, 88, fill="white", stroke=NAVY, sw=1.4, rx=12, shadow=True)
            b += text(x + 14, y + 66, st, size=15, weight="700")
            b += text(x + 14, y + 86, ss, size=12, color=GRAY)
            prev = x + sw_
            x += sw_ + 36
        b += arrow([(prev, y + 78), (1260, y + 78)], LAVA)
        b += rect(1260, y + 28, 284, 100, fill=LLAVA, stroke=LAVA, sw=1.8, rx=14, shadow=True)
        b += text(1278, y + 66, rt, size=15, weight="700")
        b += text(1278, y + 88, rs, size=12.5, color=GRAY)
    b += text(W / 2, 128, "Azure resource  →  how Databricks authenticates & reaches it  →  what you use in code",
              size=14, color=GRAY, anchor="middle", italic=True)
    frame("How Databricks connects to each Azure service",
          "Identity, secrets and network paths, all governed by Unity Catalog, with no keys in code",
          b, "02_connectivity")


def d03_uc_storage():
    b = ""
    b += zone(36, 130, 470, 690, "Azure", AZURE, LAZ)
    b += zone(536, 130, 1028, 690, "Unity Catalog (metastore)", LAVA, LLAVA)
    b += card(60, 180, 420, 110, "Access Connector", "system-assigned managed identity\nRBAC on the storage account", ico="mi", accent=AZURE)
    b += card(60, 330, 420, 130, "ADLS Gen2 account", "container landing/   (raw files)\ncontainer lakehouse/ (Delta tables)", ico="adls", accent=AZURE)
    roles = ["Storage Blob Data Contributor", "Storage Queue Data Contributor", "Storage Account Contributor", "EventGrid EventSubscription Contributor"]
    b += rect(60, 500, 420, 200, fill="white", stroke=AZURE, sw=1.4, rx=14)
    b += text(78, 528, "Roles granted to the Access Connector", size=14, weight="700", color=AZURE)
    for i, r in enumerate(roles):
        b += text(92, 560 + i * 34, "✓  " + r, size=13.5)
    b += text(78, 728, "Queue + Event Grid roles let Databricks create\nthe file-event plumbing for you.", size=12.5, color=GRAY)
    b += arrow([(270, 290), (270, 330)], AZURE, label="RBAC", ldx=34)
    # UC side
    b += card(570, 180, 300, 110, "Storage credential", "c360az_adls_mi\n→ Access Connector ID", accent=LAVA)
    b += card(930, 160, 300, 110, "External location", "c360az_landing\nabfss://landing@…  ·  file events ON", accent=LAVA)
    b += card(930, 300, 300, 110, "External location", "c360az_lakehouse\nabfss://lakehouse@…", accent=LAVA)
    b += card(1290, 160, 250, 110, "External volume", "/Volumes/c360_azure/\nretail/landing", accent=LAVA)
    b += card(1290, 300, 250, 110, "Catalog c360_azure", "managed storage =\nlakehouse container", accent=LAVA)
    b += arrow([(870, 235), (930, 215)], LAVA, curved=True)
    b += arrow([(870, 235), (930, 355)], LAVA, curved=True)
    b += arrow([(1230, 215), (1290, 215)], LAVA)
    b += arrow([(1230, 355), (1290, 355)], LAVA)
    b += arrow([(480, 235), (570, 235)], NAVY, label="wraps", ldy=-16)
    # tables
    b += rect(570, 460, 970, 330, fill="white", stroke=LAVA, sw=1.4, rx=16)
    b += text(590, 490, "What you get", size=16, weight="700", color=LAVA)
    items = [("Governed file access", "browse/read /Volumes/… · no mounts, keys or SAS"),
             ("Tables in your storage", "bronze/silver/gold Delta in lakehouse/ (managed)"),
             ("Least privilege", "GRANT READ FILES / CREATE TABLE per location"),
             ("Audit & lineage", "every read/write attributed to a user or principal"),
             ("File events", "Event Grid + queue created & managed by Databricks")]
    for i, (t, s) in enumerate(items):
        yy = 530 + i * 50
        b += f'<circle cx="602" cy="{yy - 5}" r="7" fill="{GREEN}"/>'
        b += text(620, yy, t, size=15, weight="700") + text(860, yy, s, size=14, color=GRAY)
    b += arrow([(1415, 410), (1415, 460)], LAVA)
    frame("Storage: identity → credential → locations → tables",
          "Unity Catalog reaches ADLS through the Access Connector's managed identity", b, "03_uc_storage")


def d04_autoloader():
    b = ""
    steps = [
        ("adls", "File lands", "CRM export written to\nlanding/crm/users/", AZURE),
        ("eg", "BlobCreated event", "storage emits an event to\nthe Event Grid system topic", AZURE),
        ("queue", "Managed queue", "Databricks-created queue\n(per external location)", AZURE),
        ("dbx", "Auto Loader", "reads notifications, no listing\nschema inference + evolution", LAVA),
        ("dbx", "churn_users_bronze", "streaming table\nexactly-once, checkpointed", LAVA),
    ]
    x, y, w, h, gap = 48, 170, 270, 230, 36
    for i, (ic, t, s, c) in enumerate(steps):
        xx = x + i * (w + gap)
        b += rect(xx, y, w, h, fill="white", stroke=c, sw=1.8, rx=16, shadow=True)
        b += badge(xx + 30, y + 30, i + 1, color=c)
        b += icon(ic, xx + w / 2 - 32, y + 50, 64)
        b += text(xx + w / 2, y + 150, t, size=17, weight="700", anchor="middle")
        b += text(xx + w / 2, y + 176, s, size=13, color=GRAY, anchor="middle")
        if i < len(steps) - 1:
            b += arrow([(xx + w + 2, y + h / 2), (xx + w + gap - 2, y + h / 2)], c if i < 2 else LAVA, sw=2.6)
    # code
    b += rect(48, 440, 760, 260, fill=NAVY, stroke=NAVY, rx=16)
    b += text(72, 474, "01_bronze.py", size=13, weight="700", color="#9FB3C2")
    code = ['spark.readStream.format("cloudFiles")',
            '  .option("cloudFiles.format", "json")',
            '  .option("cloudFiles.inferColumnTypes", "true")',
            '  .option("cloudFiles.useManagedFileEvents", "true")',
            '  .load("/Volumes/c360_azure/retail/landing/crm/users")',
            '  .select("*", col("_metadata.file_path").alias("_source_file"))']
    for i, ln in enumerate(code):
        b += mono(72, 510 + i * 28, ln, size=15, color="#FFB4A8" if "ManagedFileEvents" in ln else "white")
    # comparison
    b += rect(840, 440, 712, 260, fill=LGRAY, stroke=MGRAY, rx=16)
    b += text(864, 474, "Why file events?", size=17, weight="700")
    rowsx = [("", "Directory listing", "Managed file events"),
             ("Discovery", "list the whole folder each run", "read new-file notifications"),
             ("Cost at scale", "grows with # of files", "flat, event-driven"),
             ("Setup", "none", "one flag on the external location"),
             ("Shared", "per stream", "one queue for all streams on the location")]
    for i, (a, l, r) in enumerate(rowsx):
        yy = 512 + i * 38
        wt = "700" if i == 0 else "400"
        b += text(864, yy, a, size=14, weight="700")
        b += text(1010, yy, l, size=14, weight=wt, color=GRAY)
        b += text(1270, yy, r, size=14, weight=wt, color=GREEN if i else NAVY)
    b += pill(48, 760, "Exactly-once", GREEN, fill=LGREEN, size=13)
    b += pill(190, 760, "Schema evolution + _rescued_data", GREEN, fill=LGREEN, size=13)
    b += pill(470, 760, "No mounts / no keys (managed identity)", GREEN, fill=LGREEN, size=13)
    frame("Ingest 1: ADLS Gen2 → Auto Loader with managed file events",
          "New CRM files are discovered through Event Grid notifications instead of listing directories", b, "04_autoloader_file_events")


def d05_federation():
    b = ""
    b += zone(36, 130, 600, 570, "Azure Databricks", LAVA, LLAVA)
    b += zone(676, 130, 420, 570, "Private connectivity", AZURE, LAZ)
    b += zone(1136, 130, 428, 570, "Azure SQL (ERP)", AZURE, LAZ)
    b += card(60, 176, 552, 104, "Unity Catalog", "connection c360az_azsql_erp (SQLSERVER)\n→ foreign catalog azsql_erp  ·  GRANT USE / SELECT", ico="dbx", accent=LAVA)
    b += rect(60, 300, 552, 176, fill="white", stroke=LAVA, sw=1.6, rx=14, shadow=True)
    b += text(80, 332, "Classic compute (workspace VNet)", size=16, weight="700")
    b += text(80, 356, "pipeline target `classic`, presenter cluster", size=13, color=GRAY)
    b += pill(80, 390, "VERIFIED", GREEN, fill=LGREEN, size=12)
    b += text(80, 428, "VNet-injected subnets resolve\nsql-…database.windows.net → 10.x", size=13.5)
    b += rect(60, 496, 552, 176, fill="white", stroke=LAVA, sw=1.6, rx=14, shadow=True, dash="7 5")
    b += text(80, 528, "Serverless compute (NCC)", size=16, weight="700")
    b += text(80, 552, "pipeline target `dev`, SQL warehouses", size=13, color=GRAY)
    b += pill(80, 586, "NCC PE ESTABLISHED · DNS pending", AMBER, fill="#FFF6E0", size=12)
    b += text(80, 624, "Databricks-managed private endpoint,\napproved on the SQL server", size=13.5)
    b += card(700, 324, 372, 128, "Private endpoint", "pe-sql-… in the PE subnet\n+ privatelink.database.windows.net", ico="pe", accent=AZURE)
    b += card(700, 520, 372, 128, "NCC private endpoint", "created by Databricks,\napproved by you (Terraform)", ico="pe", accent=AZURE)
    b += card(1160, 300, 380, 150, "SQL server", "public access: only the\npresenter IP (seeding)\n0.0.0.0 rules denied by policy", ico="sql", accent=AZURE)
    b += card(1160, 500, 380, 110, "erp.dbo.orders", "178k rows · typed columns", ico="sql", accent=AZURE)
    b += arrow([(612, 388), (700, 388)], LAVA, sw=2.6)
    b += arrow([(612, 584), (700, 584)], LAVA, sw=2.4, dash="7 5")
    b += arrow([(1072, 388), (1160, 375)], AZURE, sw=2.6, label="1433 private", ldy=-16)
    b += arrow([(1072, 584), (1160, 425)], AZURE, sw=2.4, dash="7 5", curved=True)
    b += arrow([(1350, 450), (1350, 500)], AZURE)
    b += rect(36, 730, 1528, 110, fill=NAVY, stroke=NAVY, rx=16)
    b += text(64, 766, "In code", size=13, weight="700", color="#9FB3C2")
    b += mono(64, 800, 'spark.read.table("azsql_erp.dbo.orders")', size=17, color="white")
    b += text(600, 800, "→ filters & aggregates are pushed down to Azure SQL; no copy job, no JDBC URL, no password in code", size=15, color="#D5DEE5")
    frame("Ingest 2: Azure SQL → Lakehouse Federation over Private Link",
          "Query the ERP in place: no copy job, no JDBC code, credentials held by a UC connection", b, "05_federation_private_link")


def d06_eventhubs():
    b = ""
    y = 190
    boxes = [
        (48, "Web & mobile app", "simulator notebook\nwrites JSON via Kafka", None, GRAY, 240),
        (330, "Event Hubs", "namespace (Standard, 1 TU)\nhub app-events · 2 partitions\nretention 1 day", "eh", AZURE, 300),
        (672, "Kafka source", "kafka.bootstrap.servers =\n<ns>.servicebus.windows.net:9093\nSASL_SSL · PLAIN", "dbx", LAVA, 300),
        (1014, "Parse + dedup", "from_json(value, schema)\nwithWatermark(1 hour)\ndropDuplicatesWithinWatermark", "dbx", LAVA, 270),
        (1326, "churn_app_events", "streaming table\noffsets checkpointed", None, LAVA, 226),
    ]
    for x, t, s, ic, c, w in boxes:
        b += rect(x, y, w, 210, fill="white", stroke=c, sw=1.8, rx=16, shadow=True)
        if ic:
            b += icon(ic, x + 18, y + 18, 46)
        b += text(x + (76 if ic else 20), y + 48, t, size=17, weight="700")
        b += text(x + 20, y + 100, s, size=13.5, color=GRAY)
    for x1, x2 in [(288, 330), (630, 672), (972, 1014), (1284, 1326)]:
        b += arrow([(x1, y + 105), (x2, y + 105)], LAVA if x1 > 600 else AZURE, sw=2.6)
    b += badge(306, y - 20, 1, AZURE) + badge(650, y - 20, 2, LAVA) + badge(992, y - 20, 3, LAVA) + badge(1304, y - 20, 4, LAVA)
    # key vault
    b += card(672, 460, 300, 100, "Key Vault", "eventhub-connection-string\n→ scope c360-kv", ico="kv", accent=AZURE, isz=44)
    b += arrow([(822, 460), (822, 400)], GRAY, dash="5 5", label="dbutils.secrets.get", ldx=0)
    # at least once box
    b += rect(1014, 460, 538, 160, fill=LGREEN, stroke=GREEN, sw=1.6, rx=16)
    b += text(1036, 494, "Why dedup?", size=17, weight="700", color=GREEN)
    b += text(1036, 524, "Kafka / Event Hubs delivery is at-least-once. In testing, a\nthrottled bulk publish (1 TU) retried and wrote ~53k events\ntwice. The watermark keeps exactly one copy per event_id.", size=14)
    # code
    b += rect(48, 640, 924, 180, fill=NAVY, stroke=NAVY, rx=16)
    code = ['jaas = (\'kafkashaded.org.apache.kafka.common.security.plain.PlainLoginModule required \'',
            '        f\'username="$ConnectionString" password="{dbutils.secrets.get(scope, key)}";\')',
            'spark.readStream.format("kafka").option("subscribe", "app-events")',
            '     .option("kafka.sasl.jaas.config", jaas)  ...  .load()']
    for i, ln in enumerate(code):
        b += mono(72, 686 + i * 30, ln, size=14, color="white")
    b += rect(1014, 640, 538, 180, fill=LGRAY, stroke=MGRAY, rx=16)
    b += text(1036, 674, "Talking points", size=16, weight="700")
    b += text(1036, 704, "• Native Kafka connector, no extra library\n• Secret never in code or notebook output\n• Offsets checkpointed: restart = resume\n• Production: Entra ID (OAuth) instead of SAS", size=14)
    frame("Ingest 3: Event Hubs → Structured Streaming via the Kafka endpoint",
          "App clickstream is consumed with the built-in Kafka source; duplicates from at-least-once delivery are dropped",
          b, "06_eventhubs_kafka")


def d07_medallion():
    b = ""
    cols = [(48, "Sources (Azure)", NAVY), (400, "Bronze  ·  raw, incremental", BRONZE), (790, "Silver  ·  clean & validated", SILVER), (1180, "Gold  ·  business ready", GOLD)]
    for x, t, c in cols:
        b += text(x, 150, t, size=18, weight="700", color=c)
        b += f'<rect x="{x}" y="160" width="{330 if x < 1180 else 372}" height="4" rx="2" fill="{c}"/>'
    rows = [210, 410, 610]
    srcs = [("ADLS Gen2", "crm/users JSON", "adls"), ("Azure SQL", "dbo.orders", "sql"), ("Event Hubs", "app-events", "eh")]
    for (t, s, i), y in zip(srcs, rows):
        b += card(48, y, 300, 110, t, s, ico=i, accent=AZURE)
    br = [("churn_users_bronze", "streaming table · Auto Loader", "expect: _rescued_data IS NULL"),
          ("churn_orders_bronze", "materialized view · federation", "expect: id IS NOT NULL"),
          ("churn_app_events", "streaming table · Kafka + dedup", "expect: user_id, event_id NOT NULL")]
    for (n, k, e), y in zip(br, rows):
        b += table_card(400, y, 340, 110, n, k, BRONZE, e)
        b += arrow([(348, y + 55), (400, y + 55)], NAVY)
    b += table_card(790, rows[0], 340, 110, "churn_users", "streaming table · sha1(email), dates", SILVER, "drop: user_id IS NULL")
    b += table_card(790, rows[1], 340, 110, "churn_orders", "materialized view · typed", SILVER, "drop: order/user id IS NULL")
    b += arrow([(740, rows[0] + 55), (790, rows[0] + 55)], NAVY)
    b += arrow([(740, rows[1] + 55), (790, rows[1] + 55)], NAVY)
    b += table_card(1180, 300, 372, 150, "churn_features", "materialized view · 1 row per customer", GOLD, "orders + events + profile → ML / BI")
    b += table_card(1180, 520, 372, 110, "c360_ingestion_summary", "rows landed per Azure source", GOLD)
    b += arrow([(1130, rows[0] + 55), (1180, 350)], NAVY, curved=True)
    b += arrow([(1130, rows[1] + 55), (1180, 385)], NAVY, curved=True)
    b += arrow([(740, rows[2] + 45), (1152, rows[2] + 45), (1152, 425), (1180, 425)], NAVY)
    b += arrow([(740, rows[2] + 75), (1164, rows[2] + 75), (1164, 590), (1180, 590)], GRAY, dash="5 5")
    b += rect(48, 760, 1504, 70, fill=LGRAY, stroke=MGRAY, rx=14)
    b += text(72, 802, "Same silver/gold logic and table names as the original dbdemos C360 → its governance, AutoML, AI/BI and Genie notebooks run unchanged.",
              size=15, color=NAVY)
    frame("One Lakeflow Declarative Pipeline: bronze → silver → gold",
          "Three ingestion patterns feed the medallion layers; expectations enforce data quality declaratively", b, "07_medallion_pipeline")


def d08_live():
    b = ""
    steps = [
        ("Snapshot", "Q1: rows per source\n(c360_ingestion_summary)", "SELECT … summary", NAVY, None),
        ("New CRM files", "upload to ADLS\nlanding/crm/users", "drop_new_users.sh 5", AZURE, "adls"),
        ("New ERP orders", "insert into Azure SQL\n(visible via federation)", "seed_azure_sql.py\n--mode incremental", AZURE, "sql"),
        ("New app events", "publish a wave to\nEvent Hubs (Kafka)", "live_tick job · wave=2", AZURE, "eh"),
        ("Pipeline update", "only the delta is\nread and processed", "refresh_pipeline task", LAVA, "dbx"),
    ]
    x0, y, w, h, gap = 48, 170, 280, 300, 26
    b += f'<rect x="{x0}" y="{y + h + 40}" width="{5 * w + 4 * gap}" height="6" rx="3" fill="{MGRAY}"/>'
    for i, (t, s, cmd, c, ic) in enumerate(steps):
        x = x0 + i * (w + gap)
        b += rect(x, y, w, h, fill="white", stroke=c, sw=1.8, rx=16, shadow=True)
        b += badge(x + 32, y + 32, i + 1, c)
        if ic:
            b += icon(ic, x + w - 78, y + 14, 56)
        b += text(x + 22, y + 108, t, size=19, weight="700")
        b += text(x + 22, y + 140, s, size=14.5, color=GRAY)
        b += rect(x + 16, y + h - 74, w - 32, 50, fill=NAVY, stroke=NAVY, rx=10)
        lines = cmd.split("\n")
        for j, ln in enumerate(lines):
            b += mono(x + w / 2, y + h - 43 - 8 * (len(lines) - 1) + j * 17, ln, size=13, color="white", anchor="middle")
        b += f'<circle cx="{x + w / 2}" cy="{y + h + 43}" r="9" fill="{c}"/>'
        if i < 4:
            b += arrow([(x + w + 2, y + h / 2), (x + w + gap - 2, y + h / 2)], NAVY)
    b += rect(48, 580, 1504, 230, fill=LGREEN, stroke=GREEN, sw=1.8, rx=18)
    b += text(76, 620, "What the audience sees (rehearsal numbers)", size=18, weight="700", color=GREEN)
    res = [("CRM users (Auto Loader)", "54,953 → 61,934", "+6,981 = exactly the 10 new files"),
           ("ERP orders (Federation)", "160,253 → 178,061", "+17,808 new orders, live in Azure SQL"),
           ("App events (Event Hubs)", "+1 wave", "only the new offsets; duplicates dropped")]
    for i, (a, n, s) in enumerate(res):
        x = 76 + i * 495
        b += text(x, 670, a, size=15, weight="700")
        b += text(x, 712, n, size=28, weight="700", color=NAVY)
        b += text(x, 744, s, size=14, color=GRAY)
    b += text(76, 790, "Message: three Azure sources, three ingestion patterns, one declarative pipeline, and nothing is reprocessed.",
              size=15, weight="600", color=NAVY)
    frame("Live: new data arrives in Azure → incremental ingestion",
          "Each Azure source produces new data during the session; the next pipeline update processes only that delta",
          b, "08_live_incremental")


def d09_iac():
    b = ""
    b += card(48, 330, 260, 150, "GitHub repo", "megachivo/\nazure-c360-demo", ico="gh", accent=NAVY, isz=52)
    b += rect(372, 140, 560, 330, fill=LAZ, stroke=AZURE, sw=1.8, rx=18)
    b += icon("tf", 392, 158, 48)
    b += text(452, 192, "Terraform  ·  infra/terraform", size=18, weight="700", color=AZURE)
    tfr = [("azure.tf", "RG, ADLS, Access Connector, Event Hubs,\nAzure SQL, Key Vault, RBAC"),
           ("databricks.tf", "storage credential, external locations (file events),\ncatalog, volume, KV scope, SQL connection, foreign catalog"),
           ("ncc.tf / classic_private_endpoint.tf", "private endpoints to Azure SQL\n(serverless NCC + workspace VNet)")]
    for i, (f, s) in enumerate(tfr):
        yy = 236 + i * 76
        b += mono(396, yy, f, size=14, color=AZURE)
        b += text(396, yy + 22, s, size=13, color=NAVY)
    b += rect(372, 510, 560, 280, fill=LLAVA, stroke=LAVA, sw=1.8, rx=18)
    b += icon("dbx", 392, 528, 46)
    b += text(452, 560, "Declarative Automation Bundle  ·  bundle/", size=18, weight="700", color=LAVA)
    dab = [("c360_pipeline.pipeline.yml", "Lakeflow pipeline (serverless or classic target)"),
           ("c360_*.job.yml", "initial load, live tick, tour jobs"),
           ("src/", "pipeline code, simulators, workshop notebooks")]
    for i, (f, s) in enumerate(dab):
        yy = 610 + i * 56
        b += mono(396, yy, f, size=14, color=LAVA)
        b += text(396, yy + 22, s, size=13)
    b += card(1000, 160, 260, 120, "Azure resources", "rg-<prefix>-<suffix>", ico="adls", accent=AZURE)
    b += card(1000, 320, 260, 120, "Unity Catalog", "credentials, locations,\ncatalogs, connection", ico="dbx", accent=LAVA)
    b += card(1000, 560, 260, 120, "Pipeline + jobs", "deployed per target\n(dev / classic / prod)", ico="dbx", accent=LAVA)
    b += card(1320, 330, 232, 140, "Seed & reset", "seed_data.sh\nreset_demo.sh\nteardown.sh", accent=NAVY)
    b += arrow([(308, 405), (372, 300)], NAVY, curved=True)
    b += arrow([(308, 405), (372, 650)], NAVY, curved=True)
    b += arrow([(932, 300), (1000, 220)], AZURE, curved=True, label="terraform apply", lpos=0.5, ldy=-10)
    b += arrow([(932, 300), (1000, 380)], AZURE, curved=True)
    b += arrow([(932, 650), (1000, 620)], LAVA, curved=True, label="bundle deploy", lpos=0.3, ldy=-30)
    b += arrow([(1260, 220), (1320, 380)], NAVY, dash="5 5", curved=True)
    b += rect(48, 820, 1504, 2, fill=MGRAY, stroke=MGRAY, rx=1)
    b += text(48, 852, "terraform apply  →  scripts/seed_data.sh  →  databricks bundle deploy -t classic  →  bundle run c360_azure_initial_load",
              size=15, weight="600", color=NAVY)
    frame("Everything as code: Terraform + Declarative Automation Bundle",
          "Rebuild the whole demo in any Azure subscription and workspace, or promote it dev → prod from CI/CD", b, "09_iac_deployment")


if __name__ == "__main__":
    for fn in [d01_architecture, d02_connectivity, d03_uc_storage, d04_autoloader, d05_federation,
               d06_eventhubs, d07_medallion, d08_live, d09_iac]:
        fn()

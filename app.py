import json
import math
import os
import tempfile
import ezdxf
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

try:
    from shapely.geometry import LineString, MultiLineString, Polygon, MultiPolygon, GeometryCollection
    from shapely.ops import linemerge, nearest_points, unary_union
except ImportError:
    st.error("مكتبة shapely غير مثبتة. يرجى تثبيتها بالأمر: pip install shapely")
    st.stop()

try:
    import plotly.graph_objects as go
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False

st.set_page_config(page_title="حصر الكميات الذكي (BOQ) — متعدد الأدوار", layout="wide")

# ---------------------------------------------------------
# تفعيل الاتجاه من اليمين إلى اليسار (RTL) وتثبيت التبويبات وتنسيق الجداول
# ---------------------------------------------------------
st.markdown(
    """
    <style>
        html, body, [class*="css"], .stApp {
            direction: rtl !important;
            text-align: right !important;
        }
        .stMarkdown, .stText, p, h1, h2, h3, h4, label, .stRadio, .stAlert {
            direction: rtl !important;
            text-align: right !important;
        }
        [data-testid="stMetricValue"], [data-testid="stMetricLabel"] {
            direction: rtl !important;
            text-align: right !important;
        }
        input[type="number"], input[type="text"], input[type="password"] {
            text-align: right !important;
        }

        /* تثبيت علامات التبويب بشكل دائم في أعلى الصفحة */
        div[data-testid="stTabs"] div[role="tablist"],
        div[data-baseweb="tab-list"] {
            position: fixed !important;
            top: 3.5rem !important;
            right: 0 !important;
            left: 0 !important;
            width: 100vw !important;
            z-index: 99999 !important;
            background-color: #ffffff !important;
            padding: 0.55rem 2.5rem 0.25rem 2.5rem !important;
            border-bottom: 2px solid #cbd5e1 !important;
            box-shadow: 0 3px 10px rgba(0, 0, 0, 0.08) !important;
            overflow-x: auto !important;
            flex-wrap: nowrap !important;
        }

        /* مسافة علوية حتى لا يغطي الشريط الثابت عنوان المشروع */
        .block-container {
            padding-top: 7rem !important;
        }

        .welcome-card {
            background-color: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 1.5rem;
            margin-bottom: 1rem;
            box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
        }

        .rtl-table-wrap {
            direction: rtl !important;
            overflow-x: auto;
            width: 100%;
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            margin-top: 0.5rem;
            margin-bottom: 1rem;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
        }
        table.rtl-table {
            width: 100%;
            border-collapse: collapse;
            direction: rtl !important;
            text-align: right !important;
            font-size: 0.92rem;
            background-color: #ffffff;
            color: #1e293b;
        }
        table.rtl-table thead th {
            background-color: #1e293b;
            color: #ffffff;
            font-weight: 600;
            padding: 10px 14px;
            border-bottom: 2px solid #0f172a;
            white-space: nowrap;
            text-align: right !important;
        }
        table.rtl-table tbody td {
            padding: 9px 14px;
            border-bottom: 1px solid #e2e8f0;
            white-space: nowrap;
            text-align: right !important;
        }
        table.rtl-table tbody tr:nth-child(even) {
            background-color: #f8fafc;
        }
        table.rtl-table tbody tr:hover {
            background-color: #eff6ff;
        }
        table.rtl-table th:first-child,
        table.rtl-table td:first-child {
            position: sticky;
            right: 0;
            z-index: 2;
            font-weight: 600;
        }
        table.rtl-table thead th:first-child {
            background-color: #0f172a;
            z-index: 3;
        }
        table.rtl-table tbody tr:nth-child(odd) td:first-child {
            background-color: #ffffff;
        }
        table.rtl-table tbody tr:nth-child(even) td:first-child {
            background-color: #f8fafc;
        }
        table.rtl-table tbody tr:hover td:first-child {
            background-color: #eff6ff;
        }
        table.rtl-table.has-total-row tbody tr:last-child,
        table.rtl-table.has-total-row tbody tr:last-child td,
        table.rtl-table.has-total-row tbody tr:last-child td:first-child {
            background-color: #e2e8f0 !important;
            color: #0f172a !important;
            font-weight: 700 !important;
            border-top: 2px solid #1e293b;
        }

        @media (max-width: 768px) {
            .block-container {
                padding-top: 6.5rem !important;
                padding-left: 0.75rem !important;
                padding-right: 0.75rem !important;
                padding-bottom: 2rem !important;
            }
            div[data-testid="stTabs"] div[role="tablist"],
            div[data-baseweb="tab-list"] {
                top: 3rem !important;
                padding: 0.45rem 0.75rem 0.2rem 0.75rem !important;
            }
            h1 {
                font-size: 1.4rem !important;
                line-height: 1.4 !important;
            }
            h2, h3 {
                font-size: 1.12rem !important;
                line-height: 1.4 !important;
            }
            [data-testid="stMetricValue"] {
                font-size: 1.15rem !important;
            }
            .stButton > button, .stDownloadButton > button {
                width: 100% !important;
                min-height: 2.75rem !important;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def inject_fixed_tabs_and_scroll():
    """يثبت شريط التبويبات بشكل مضمون ويصعد الصفحة للأعلى عند تبديل التبويب."""
    components.html(
        """
        <script>
            const doc = window.parent.document;

            function enforceFixedTabs() {
                const tabList = doc.querySelector('div[data-testid="stTabs"] div[role="tablist"]')
                             || doc.querySelector('div[data-baseweb="tab-list"]');
                if (tabList) {
                    const header = doc.querySelector('header[data-testid="stHeader"]');
                    const headerH = header ? header.getBoundingClientRect().height : 56;
                    tabList.style.setProperty("position", "fixed", "important");
                    tabList.style.setProperty("top", headerH + "px", "important");
                    tabList.style.setProperty("left", "0", "important");
                    tabList.style.setProperty("right", "0", "important");
                    tabList.style.setProperty("width", "100vw", "important");
                    tabList.style.setProperty("z-index", "99999", "important");
                    tabList.style.setProperty("background-color", "#ffffff", "important");
                }

                const tabButtons = doc.querySelectorAll('button[role="tab"], button[data-baseweb="tab"]');
                tabButtons.forEach(btn => {
                    if (!btn.dataset.scrollBound) {
                        btn.dataset.scrollBound = "true";
                        btn.addEventListener("click", () => {
                            const containers = [
                                doc.querySelector('section[data-testid="stMain"]'),
                                doc.querySelector('div[data-testid="stAppViewContainer"]'),
                                doc.documentElement,
                                doc.body
                            ];
                            containers.forEach(el => {
                                if (el && typeof el.scrollTo === "function") {
                                    el.scrollTo({ top: 0, behavior: "smooth" });
                                }
                            });
                            window.parent.scrollTo({ top: 0, behavior: "smooth" });
                        });
                    }
                });
            }

            enforceFixedTabs();
            setTimeout(enforceFixedTabs, 300);
            setTimeout(enforceFixedTabs, 1000);
        </script>
        """,
        height=0,
    )


# ---------------------------------------------------------
# الثوابت والدوال المساعدة
# ---------------------------------------------------------
INSUNITS_MAP = {
    0: ("غير محددة في الملف (Unitless)", 1.0),
    1: ("بوصة (Inches -> m)", 0.0254),
    2: ("قدم (Feet -> m)", 0.3048),
    3: ("ميل (Miles -> m)", 1609.344),
    4: ("ملليمتر (mm -> m)", 0.001),
    5: ("سنتيمتر (cm -> m)", 0.01),
    6: ("متر (m -> m)", 1.0),
    7: ("كيلومتر (km -> m)", 1000.0),
}

CEMENT_UNIT_OPTIONS = ["شوال (50 كجم)", "طن (1000 كجم)"]
CEMENT_DENSITY_KG_PER_M3 = 1440.0
PX_PER_METER_AT_1_1 = 3779.527559

DEFAULT_FLOOR_NAMES = [
    "الدور الأرضي",
    "الدور الأول",
    "الدور الثاني",
    "الدور الثالث",
    "الدور الرابع",
    "الدور الخامس",
    "الملحق العلوي",
]

DEFAULT_ROOM_CATEGORIES = ["غرفة", "صالة", "حمام", "مطبخ", "حوش"]


def default_floor_name(idx: int) -> str:
    if idx < len(DEFAULT_FLOOR_NAMES):
        return DEFAULT_FLOOR_NAMES[idx]
    return f"الدور {idx + 1}"


def render_rtl_table(df: pd.DataFrame, highlight_last_row: bool = False):
    display_df = df.copy()
    for col in display_df.columns:
        if pd.api.types.is_float_dtype(display_df[col]):
            display_df[col] = display_df[col].map(lambda x: f"{x:,.2f}" if pd.notna(x) else "—")
        elif pd.api.types.is_integer_dtype(display_df[col]):
            display_df[col] = display_df[col].map(lambda x: f"{x:,}" if pd.notna(x) else "—")

    table_classes = "rtl-table has-total-row" if highlight_last_row else "rtl-table"
    html_table = display_df.to_html(index=False, classes=table_classes, escape=True)
    st.markdown(f'<div class="rtl-table-wrap">{html_table}</div>', unsafe_allow_html=True)


def round_up_if_fraction(val: float) -> int:
    if val <= 0:
        return 0
    return int(math.ceil(val - 1e-12))


def build_rounded_table(stages_df: pd.DataFrame) -> pd.DataFrame:
    rounded_df = stages_df.copy()
    numeric_cols = [
        col for col in stages_df.columns
        if col not in ("البند", "النوع") and pd.api.types.is_numeric_dtype(stages_df[col])
    ]
    for col in numeric_cols:
        rounded_df[f"{col} [مقرب لأعلى]"] = (
            pd.to_numeric(rounded_df[col], errors="coerce").fillna(0.0).apply(round_up_if_fraction).astype(int)
        )
    return rounded_df


def get_dimension_value(ent) -> float:
    try:
        val = ent.get_measurement()
        if val is not None and val > 0:
            return float(val)
    except Exception:
        pass
    val = ent.dxf.get("actual_measurement", 0.0)
    return float(val) if val else 0.0


def get_dimension_segment(ent) -> list[tuple[float, float]] | None:
    try:
        if ent.dxf.hasattr("defpoint2") and ent.dxf.hasattr("defpoint3"):
            p1 = ent.dxf.defpoint2
            p2 = ent.dxf.defpoint3
            if math.dist((p1.x, p1.y), (p2.x, p2.y)) > 1e-9:
                return [(float(p1.x), float(p1.y)), (float(p2.x), float(p2.y))]
    except Exception:
        pass
    return None


def extract_entity_segments(entity) -> list[list[tuple[float, float]]]:
    etype = entity.dxftype()
    if etype == "LINE":
        p1 = entity.dxf.start
        p2 = entity.dxf.end
        if math.dist((p1.x, p1.y), (p2.x, p2.y)) > 1e-9:
            return [[(p1.x, p1.y), (p2.x, p2.y)]]
    elif etype == "LWPOLYLINE":
        pts = [(p[0], p[1]) for p in entity.get_points(format="xy")]
        if entity.closed and len(pts) > 2:
            pts.append(pts[0])
        if len(pts) >= 2:
            return [pts]
    elif etype == "POLYLINE":
        pts = [(v.dxf.location.x, v.dxf.location.y) for v in entity.vertices]
        if entity.is_closed and len(pts) > 2:
            pts.append(pts[0])
        if len(pts) >= 2:
            return [pts]
    return []


@st.cache_data(show_spinner="جاري تحليل ملف الأوتوكاد...")
def parse_dxf_bytes(file_bytes: bytes) -> dict:
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        doc = ezdxf.readfile(tmp_path)
        code = int(doc.header.get("$INSUNITS", 0))
        unit_label, unit_scale = INSUNITS_MAP.get(code, (f"رمز وحدة غير معروف ({code})", 1.0))

        stats = {
            layer.dxf.name: {
                "length_raw": 0.0,
                "count": 0,
                "dim_sum_raw": 0.0,
                "dim_count": 0,
                "types": set(),
                "segments": [],
                "dim_items": [],
            }
            for layer in doc.layers
        }

        def add_entity(ent, effective_layer: str):
            stats.setdefault(
                effective_layer,
                {
                    "length_raw": 0.0,
                    "count": 0,
                    "dim_sum_raw": 0.0,
                    "dim_count": 0,
                    "types": set(),
                    "segments": [],
                    "dim_items": [],
                },
            )
            etype = ent.dxftype()
            stats[effective_layer]["types"].add(etype)

            if etype == "DIMENSION":
                dim_val = get_dimension_value(ent)
                if dim_val > 0:
                    stats[effective_layer]["dim_sum_raw"] += dim_val
                    stats[effective_layer]["dim_count"] += 1
                    dim_seg = get_dimension_segment(ent)
                    if dim_seg:
                        stats[effective_layer]["dim_items"].append(
                            {"seg": dim_seg, "width_raw": dim_val}
                        )
                return

            if etype == "INSERT":
                try:
                    for sub in ent.virtual_entities():
                        sub_layer = effective_layer if sub.dxf.layer == "0" else sub.dxf.layer
                        add_entity(sub, sub_layer)
                except Exception:
                    pass
                return

            segs = extract_entity_segments(ent)
            if segs:
                for seg in segs:
                    seg_len = sum(math.dist(seg[i], seg[i + 1]) for i in range(len(seg) - 1))
                    if seg_len > 0:
                        stats[effective_layer]["length_raw"] += seg_len
                        stats[effective_layer]["count"] += 1
                        stats[effective_layer]["segments"].append(seg)

        for ent in doc.modelspace():
            add_entity(ent, ent.dxf.layer)

        for lname in stats:
            stats[lname]["types"] = sorted(list(stats[lname]["types"]))

        return {
            "unit_code": code,
            "unit_label": unit_label,
            "unit_scale": unit_scale,
            "layer_stats": stats,
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def generate_walls_from_types(layer_stats: dict, wall_types: list[dict], unit_scale: float):
    """يولّد الجدران من عدة أنواع بسماكات مختلفة ويدمجها هندسياً بزوايا 90° قائمة لحساب المحيط الداخلي والخارجي."""
    all_lines = []
    all_polys = []
    per_type_results = []

    for wt in wall_types:
        lines = []
        for lname in wt["layers"]:
            info = layer_stats.get(lname, {})
            for seg in info.get("segments", []):
                scaled_pts = [(x * unit_scale, y * unit_scale) for x, y in seg]
                if len(scaled_pts) >= 2:
                    lines.append(LineString(scaled_pts))

        if lines:
            merged_t = unary_union(lines)
            if isinstance(merged_t, MultiLineString):
                merged_t = linemerge(merged_t)
            t_len = round(float(merged_t.length), 2)
            half_t = max(float(wt["thickness"]) / 2.0, 0.001)
            poly_t = merged_t.buffer(half_t, join_style=2, cap_style=3)
            all_lines.extend(lines)
            all_polys.append(poly_t)
            per_type_results.append(
                {
                    "name": wt["name"],
                    "thickness": float(wt["thickness"]),
                    "length_m": t_len,
                }
            )
        else:
            per_type_results.append(
                {
                    "name": wt["name"],
                    "thickness": float(wt["thickness"]),
                    "length_m": 0.0,
                }
            )

    if not all_lines:
        return 0.0, 0.0, 0.0, None, None, per_type_results

    merged_centerlines = unary_union(all_lines)
    total_cl_len = round(float(merged_centerlines.length), 2)
    wall_geom = unary_union(all_polys)

    ext_len = 0.0
    int_len = 0.0
    if isinstance(wall_geom, Polygon):
        ext_len = float(wall_geom.exterior.length)
        int_len = sum(float(interior.length) for interior in wall_geom.interiors)
    elif isinstance(wall_geom, MultiPolygon):
        for poly in wall_geom.geoms:
            ext_len += float(poly.exterior.length)
            int_len += sum(float(interior.length) for interior in poly.interiors)

    return total_cl_len, round(int_len, 2), round(ext_len, 2), merged_centerlines, wall_geom, per_type_results


def extract_rooms_from_walls(wall_geom) -> list[dict]:
    """يستخرج الفراغات المغلقة (الغرف) تلقائياً من الجدران المولّدة ويعطي كل فراغ معرفاً داخلياً ثابتاً."""
    raw_rooms = []
    polygons = []
    if isinstance(wall_geom, Polygon):
        polygons = [wall_geom]
    elif isinstance(wall_geom, MultiPolygon):
        polygons = list(wall_geom.geoms)

    for poly in polygons:
        for interior in poly.interiors:
            room_poly = Polygon(interior)
            area = float(room_poly.area)
            if area >= 0.25:
                pt = room_poly.representative_point()
                raw_rooms.append(
                    {
                        "area_m2": round(area, 2),
                        "perimeter_m": round(float(room_poly.length), 2),
                        "x": float(pt.x),
                        "y": float(pt.y),
                    }
                )

    raw_rooms.sort(key=lambda r: (-round(r["y"], 1), -round(r["x"], 1)))
    for idx, r in enumerate(raw_rooms, start=1):
        r["id"] = idx
    return raw_rooms


def assign_shared_room_numbers(rooms: list[dict], room_cats: dict[int, str], default_cat: str):
    """يعطي نفس الرقم للأسماء المتشابهة (مثلاً كل غرفة تأخذ رقم 1، كل صالة رقم 2...)."""
    cat_to_num = {}
    next_num = 1
    for r in rooms:
        cat = str(room_cats.get(r["id"], default_cat)).strip() or default_cat
        if cat not in cat_to_num:
            cat_to_num[cat] = next_num
            next_num += 1
        r["cat"] = cat
        r["display_num"] = cat_to_num[cat]


def get_nearest_wall_direction(pt, merged_centerlines) -> tuple[float, float] | None:
    if merged_centerlines is None or merged_centerlines.is_empty:
        return None

    best_dist = float("inf")
    best_dir = None

    def scan(geom):
        nonlocal best_dist, best_dir
        if isinstance(geom, LineString):
            coords = list(geom.coords)
            for i in range(len(coords) - 1):
                seg = LineString([coords[i], coords[i + 1]])
                d = seg.distance(pt)
                if d < best_dist:
                    dx = coords[i + 1][0] - coords[i][0]
                    dy = coords[i + 1][1] - coords[i][1]
                    L = math.hypot(dx, dy)
                    if L > 1e-9:
                        best_dist = d
                        best_dir = (dx / L, dy / L)
        elif isinstance(geom, (MultiLineString, GeometryCollection)):
            for g in geom.geoms:
                scan(g)

    scan(merged_centerlines)
    return best_dir


def build_opening_rectangles(
    layer_stats: dict,
    layers: list[str],
    unit_scale: float,
    thickness_m: float,
    merged_centerlines=None,
) -> list[Polygon]:
    rects = []
    half_t = max(thickness_m / 2.0, 0.001)
    for lname in layers:
        info = layer_stats.get(lname, {})
        for item in info.get("dim_items", []):
            seg = item["seg"]
            exact_w = float(item["width_raw"]) * unit_scale
            p1 = (seg[0][0] * unit_scale, seg[0][1] * unit_scale)
            p2 = (seg[1][0] * unit_scale, seg[1][1] * unit_scale)

            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            seg_len = math.hypot(dx, dy)
            if seg_len < 1e-9 or exact_w <= 0:
                continue

            ux, uy = dx / seg_len, dy / seg_len
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            half_w = exact_w / 2.0

            if merged_centerlines is not None and not merged_centerlines.is_empty:
                mid_pt = LineString([p1, p2]).interpolate(0.5, normalized=True)
                _, snap_pt = nearest_points(mid_pt, merged_centerlines)
                wall_dir = get_nearest_wall_direction(snap_pt, merged_centerlines)
                if wall_dir is not None:
                    ux, uy = wall_dir
                mx, my = snap_pt.x, snap_pt.y

            line = LineString([(mx - ux * half_w, my - uy * half_w), (mx + ux * half_w, my + uy * half_w)])
            rect = line.buffer(half_t, cap_style=2, join_style=2)
            if isinstance(rect, Polygon) and not rect.is_empty:
                rects.append(rect)
    return rects


def extract_hatch_xy(rects: list[Polygon], spacing: float = 0.08) -> tuple[list, list]:
    hx, hy = [], []
    step = max(spacing, 0.03) * math.sqrt(2.0)

    def append_geom_lines(g):
        if isinstance(g, LineString):
            x, y = g.xy
            hx.extend(list(x) + [None])
            hy.extend(list(y) + [None])
        elif isinstance(g, (MultiLineString, GeometryCollection)):
            for sub in g.geoms:
                append_geom_lines(sub)

    for poly in rects:
        rx, ry = poly.exterior.xy
        hx.extend(list(rx) + [None])
        hy.extend(list(ry) + [None])

        minx, miny, maxx, maxy = poly.bounds
        c_start = miny - maxx
        c_end = maxy - minx
        c = c_start
        while c <= c_end:
            line = LineString([(minx - 1.0, minx - 1.0 + c), (maxx + 1.0, maxx + 1.0 + c)])
            inter = poly.intersection(line)
            if not inter.is_empty:
                append_geom_lines(inter)
            c += step

    return hx, hy


def build_walls_preview_figure(
    merged_centerlines,
    wall_geom,
    door_rects: list[Polygon] | None = None,
    window_rects: list[Polygon] | None = None,
    rooms: list[dict] | None = None,
    wall_thickness_m: float = 0.20,
    scale_denom: int | None = None,
    floor_title: str = "",
):
    fig = go.Figure()
    ext_x, ext_y = [], []
    int_x, int_y = [], []
    cl_x, cl_y = [], []

    polygons = []
    if isinstance(wall_geom, Polygon):
        polygons = [wall_geom]
    elif isinstance(wall_geom, MultiPolygon):
        polygons = list(wall_geom.geoms)

    for poly in polygons:
        x, y = poly.exterior.xy
        ext_x.extend(list(x) + [None])
        ext_y.extend(list(y) + [None])
        for interior in poly.interiors:
            ix, iy = interior.xy
            int_x.extend(list(ix) + [None])
            int_y.extend(list(iy) + [None])

    def collect_lines(geom):
        if isinstance(geom, LineString):
            x, y = geom.xy
            cl_x.extend(list(x) + [None])
            cl_y.extend(list(y) + [None])
        elif isinstance(geom, (MultiLineString, GeometryCollection)):
            for g in geom.geoms:
                collect_lines(g)

    if merged_centerlines is not None:
        collect_lines(merged_centerlines)

    if ext_x:
        fig.add_trace(go.Scatter(x=ext_x, y=ext_y, mode="lines", name="الجدار الخارجي (أحمر)", line=dict(color="#E63946", width=3), hoverinfo="skip"))
    if int_x:
        fig.add_trace(go.Scatter(x=int_x, y=int_y, mode="lines", name="الجدار الداخلي (بنفسجي)", line=dict(color="#6D28D9", width=3), hoverinfo="skip"))
    if cl_x:
        fig.add_trace(go.Scatter(x=cl_x, y=cl_y, mode="lines", name="السنترلاين / الطوب (أخضر متقطع)", line=dict(color="#2A9D8F", width=2, dash="dash"), hoverinfo="skip"))

    hatch_spacing = max(wall_thickness_m * 0.40, 0.06)

    if door_rects:
        dx, dy = extract_hatch_xy(door_rects, spacing=hatch_spacing)
        fig.add_trace(go.Scatter(x=dx, y=dy, mode="lines", name="الأبواب المخصومة (تهشير أسود 45°)", line=dict(color="#000000", width=2), hoverinfo="skip"))
    if window_rects:
        wx, wy = extract_hatch_xy(window_rects, spacing=hatch_spacing)
        fig.add_trace(go.Scatter(x=wx, y=wy, mode="lines", name="الشبابيك المخصومة (تهشير أزرق 45°)", line=dict(color="#0066FF", width=2), hoverinfo="skip"))

    annotations = []
    if rooms:
        fig.add_trace(
            go.Scatter(
                x=[r["x"] for r in rooms],
                y=[r["y"] for r in rooms],
                mode="markers+text",
                name="الفراغات (اضغط للتعديل)",
                text=[str(r["display_num"]) for r in rooms],
                customdata=[r["id"] for r in rooms],
                textposition="middle center",
                textfont=dict(color="#FFFFFF", size=12, family="Arial Black"),
                marker=dict(size=26, color="#0F172A", line=dict(color="#FFFFFF", width=2)),
                hovertext=[
                    f"{r['display_num']} - {r['cat']} | المساحة: {r['area_m2']} م² (اضغط للتعديل)"
                    for r in rooms
                ],
                hoverinfo="text",
            )
        )
        for r in rooms:
            annotations.append(
                dict(
                    x=r["x"],
                    y=r["y"],
                    text=f"<b>{r['display_num']} - {r['cat']}</b>",
                    showarrow=False,
                    yshift=-24,
                    font=dict(size=12, color="#0F172A"),
                    bgcolor="rgba(255, 255, 255, 0.88)",
                    bordercolor="#CBD5E1",
                    borderwidth=1,
                    borderpad=3,
                )
            )

    scale_title = f"مقياس الرسم 1:{scale_denom}" if scale_denom else "مقياس تلقائي"
    layout_kwargs = dict(
        title=f"معاينة {floor_title} ({scale_title}) — اضغط على رقم أي فراغ لتعديله",
        xaxis_title="المحور X (م)",
        yaxis_title="المحور Y (م)",
        clickmode="event+select",
        yaxis=dict(scaleanchor="x", scaleratio=1, dtick=0.5 if (scale_denom and scale_denom <= 25) else 1.0),
        xaxis=dict(dtick=0.5 if (scale_denom and scale_denom <= 25) else 1.0),
        annotations=annotations,
        legend=dict(
            title=dict(text="مفتاح الألوان"),
            orientation="v",
            yanchor="top",
            y=1.0,
            xanchor="left",
            x=1.02,
            bgcolor="#FFFFFF",
            bordercolor="#CBD5E1",
            borderwidth=1,
        ),
        margin=dict(l=55, r=230, t=65, b=50),
        plot_bgcolor="#FAFAFA",
    )

    if scale_denom and wall_geom is not None:
        minx, miny, maxx, maxy = wall_geom.bounds
        pad_m = 0.5
        span_x = max((maxx - minx) + 2.0 * pad_m, 1.0)
        span_y = max((maxy - miny) + 2.0 * pad_m, 1.0)
        px_per_m = PX_PER_METER_AT_1_1 / float(scale_denom)
        plot_w = int(round(span_x * px_per_m))
        plot_h = int(round(span_y * px_per_m))
        layout_kwargs["width"] = max(460, min(plot_w + 285, 2200))
        layout_kwargs["height"] = max(360, min(plot_h + 115, 1800))
        layout_kwargs["xaxis"]["range"] = [minx - pad_m, maxx + pad_m]
        layout_kwargs["yaxis"]["range"] = [miny - pad_m, maxy + pad_m]
    else:
        layout_kwargs["height"] = 520

    fig.update_layout(**layout_kwargs)
    return fig


def calc_opening_from_dim_layers(
    layer_stats: dict, layers: list[str], unit_scale: float, height_m: float
) -> tuple[float, float, int]:
    total_raw = 0.0
    total_cnt = 0
    for l in layers:
        info = layer_stats.get(l, {})
        total_raw += info.get("dim_sum_raw", 0.0)
        total_cnt += info.get("dim_count", 0)
    total_width_m = round(total_raw * unit_scale, 2)
    deduction_m2 = round(total_width_m * height_m, 2)
    return total_width_m, deduction_m2, total_cnt


def mortar_materials(
    area_series: pd.Series,
    thickness_m: float,
    waste_pct: float,
    sand_ratio_val: float,
    cement_unit_choice: str,
    dry_factor: float,
):
    mortar_vol = area_series * thickness_m * dry_factor * (1.0 + waste_pct / 100.0)
    total_parts = 1.0 + max(sand_ratio_val, 0.1)
    sand_m3 = mortar_vol * (max(sand_ratio_val, 0.0) / total_parts)
    cement_kg = mortar_vol * (1.0 / total_parts) * CEMENT_DENSITY_KG_PER_M3
    if cement_unit_choice.startswith("شوال"):
        cement_qty = (cement_kg / 50.0).round(2)
    else:
        cement_qty = (cement_kg / 1000.0).round(3)
    return cement_qty, sand_m3.round(3)


def calculate_boq(
    df: pd.DataFrame,
    wall_h: float,
    ext_h: float,
    b_len: float,
    b_h: float,
    waste_pct: float,
    int_plaster_t: float,
    ext_plaster_t: float,
    sand_ratio_val: float,
    cement_unit_choice: str,
    int_plaster_waste: float,
    ext_plaster_waste: float,
    dry_factor: float,
    int_p_cov: float,
    int_p_coats: int,
    int_p_waste: float,
    ext_p_cov: float,
    ext_p_coats: int,
    ext_p_waste: float,
) -> pd.DataFrame:
    out = df.copy()
    out["النوع"] = out.get("النوع", "طوب (سنتر لاين)").fillna("طوب (سنتر لاين)")
    out["الطول (م)"] = pd.to_numeric(out["الطول (م)"], errors="coerce").fillna(0.0)
    out["خصم الفتحات (م²)"] = pd.to_numeric(out["خصم الفتحات (م²)"], errors="coerce").fillna(0.0)

    out["الارتفاع المعتمد (م)"] = out["النوع"].apply(
        lambda t: round(ext_h, 2) if str(t) == "جدار خارجي" else round(wall_h, 2)
    )
    out["المساحة قبل حذف الفتحات (م²)"] = (out["الطول (م)"] * out["الارتفاع المعتمد (م)"]).round(2)
    out["المساحة النهائية بعد حذف الفتحات (م²)"] = (
        out["المساحة قبل حذف الفتحات (م²)"] - out["خصم الفتحات (م²)"]
    ).clip(lower=0).round(2)

    block_area = max(b_len * b_h, 0.0001)

    raw_bricks_no_waste = out.apply(
        lambda r: float(r["المساحة النهائية بعد حذف الفتحات (م²)"]) / block_area
        if str(r["النوع"]) == "طوب (سنتر لاين)"
        else 0.0,
        axis=1,
    )
    raw_bricks_with_waste = raw_bricks_no_waste * (1.0 + waste_pct / 100.0)

    out["عدد الطوب (بدون هدر)"] = raw_bricks_no_waste.round(2)
    out["عدد الطوب النهائي (مع الهدر)"] = raw_bricks_with_waste.round(2)

    int_plaster_area = out.apply(
        lambda r: float(r["المساحة النهائية بعد حذف الفتحات (م²)"])
        if str(r["النوع"]) == "جدار داخلي"
        else 0.0,
        axis=1,
    )
    ext_plaster_area = out.apply(
        lambda r: float(r["المساحة النهائية بعد حذف الفتحات (م²)"])
        if str(r["النوع"]) == "جدار خارجي"
        else 0.0,
        axis=1,
    )

    out["لياسة داخلية (م²)"] = int_plaster_area.round(2)
    out["لياسة خارجية (م²)"] = ext_plaster_area.round(2)

    c_int, s_int = mortar_materials(
        int_plaster_area, int_plaster_t, int_plaster_waste, sand_ratio_val, cement_unit_choice, dry_factor
    )
    c_ext, s_ext = mortar_materials(
        ext_plaster_area, ext_plaster_t, ext_plaster_waste, sand_ratio_val, cement_unit_choice, dry_factor
    )

    unit_tag = "شوال" if cement_unit_choice.startswith("شوال") else "طن"
    out[f"أسمنت لياسة داخلية ({unit_tag})"] = c_int
    out["رمل لياسة داخلية (م³)"] = s_int
    out[f"أسمنت لياسة خارجية ({unit_tag})"] = c_ext
    out["رمل لياسة خارجية (م³)"] = s_ext

    out["مساحة دهان داخلي (م²)"] = out["لياسة داخلية (م²)"]
    out["دهان داخلي (لتر)"] = (
        (int_plaster_area / max(int_p_cov, 0.1)) * int_p_coats * (1.0 + int_p_waste / 100.0)
    ).round(2)

    out["مساحة دهان خارجي (م²)"] = out["لياسة خارجية (م²)"]
    out["دهان خارجي (لتر)"] = (
        (ext_plaster_area / max(ext_p_cov, 0.1)) * ext_p_coats * (1.0 + ext_p_waste / 100.0)
    ).round(2)

    return out


def extract_floor_totals(
    result_df: pd.DataFrame,
    cement_unit_choice: str,
    ceramic_items: dict[str, float] | None = None,
    skirting_items: dict[str, float] | None = None,
) -> dict:
    unit_tag = "شوال" if cement_unit_choice.startswith("شوال") else "طن"
    cer_dict = {k: round(float(v), 2) for k, v in (ceramic_items or {}).items()}
    sk_dict = {k: round(float(v), 2) for k, v in (skirting_items or {}).items()}
    return {
        "bricks": round(float(result_df["عدد الطوب النهائي (مع الهدر)"].sum()), 2),
        "cement": round(
            float(
                result_df[f"أسمنت لياسة داخلية ({unit_tag})"].sum()
                + result_df[f"أسمنت لياسة خارجية ({unit_tag})"].sum()
            ),
            3,
        ),
        "sand": round(
            float(
                result_df["رمل لياسة داخلية (م³)"].sum()
                + result_df["رمل لياسة خارجية (م³)"].sum()
            ),
            3,
        ),
        "int_paint": round(float(result_df["دهان داخلي (لتر)"].sum()), 2),
        "ext_paint": round(float(result_df["دهان خارجي (لتر)"].sum()), 2),
        "int_plaster_m2": round(float(result_df["لياسة داخلية (م²)"].sum()), 2),
        "ext_plaster_m2": round(float(result_df["لياسة خارجية (م²)"].sum()), 2),
        "ceramic_items": cer_dict,
        "skirting_items": sk_dict,
    }


def totals_to_materials_df(totals: dict, cement_unit_choice: str) -> pd.DataFrame:
    unit_tag = "شوال" if cement_unit_choice.startswith("شوال") else "طن"
    rows = [
        {"البند": "الطوب", "العدد": round(totals.get("bricks", 0.0), 2), "الوحدة": "بلوك / طوبة"},
        {"البند": "الأسمنت", "العدد": round(totals.get("cement", 0.0), 2), "الوحدة": unit_tag},
        {"البند": "الرمل", "العدد": round(totals.get("sand", 0.0), 3), "الوحدة": "م³"},
        {"البند": "الدهان الداخلي", "العدد": round(totals.get("int_paint", 0.0), 2), "الوحدة": "لتر"},
        {"البند": "الدهان الخارجي", "العدد": round(totals.get("ext_paint", 0.0), 2), "الوحدة": "لتر"},
    ]

    for cname, qty_m2 in totals.get("ceramic_items", {}).items():
        rows.append({"البند": f"أرضيات — {cname}", "العدد": round(float(qty_m2), 2), "الوحدة": "م²"})

    for sname, qty_lm in totals.get("skirting_items", {}).items():
        rows.append({"البند": f"وزرات — {sname}", "العدد": round(float(qty_lm), 2), "الوحدة": "م.ط"})

    return pd.DataFrame(rows)


# ---------------------------------------------------------
# تهيئة حالة الجلسة (Session State)
# ---------------------------------------------------------
if "page" not in st.session_state:
    st.session_state["page"] = "welcome"
if "project" not in st.session_state:
    st.session_state["project"] = {}
if "floor_totals" not in st.session_state:
    st.session_state["floor_totals"] = {}


# =========================================================
# 1. الصفحة الترحيبية (Welcome UI)
# =========================================================
def render_welcome_page():
    st.title("نظام حصر الكميات الهندسي الذكي (BOQ)")
    st.markdown("أداة احترافية لحصر كميات الطوب واللياسة والدهانات والسيراميك والوزرات وتسعير المشاريع متعددة الأدوار مباشرة من مخططات الأوتوكاد (DXF).")
    st.divider()

    col_new, col_resume = st.columns(2, gap="large")

    with col_new:
        st.markdown('<div class="welcome-card"><h3>إنشاء مشروع جديد</h3><p>ابدأ مشروعاً جديداً وحدد عدد الأدوار والإعدادات الأساسية.</p></div>', unsafe_allow_html=True)
        proj_name = st.text_input("اسم المشروع:", value="فيلا سكنية", key="new_proj_name")
        client_name = st.text_input("اسم العميل / المالك (اختياري):", value="", key="new_client_name")

        c1, c2 = st.columns(2)
        with c1:
            currency = st.text_input("العملة المعتمدة:", value="ر.س", key="new_currency")
        with c2:
            num_floors = st.number_input(
                "عدد الأدوار في المشروع:",
                min_value=1,
                max_value=15,
                value=2,
                step=1,
                key="new_num_floors",
            )

        with st.expander("تخصيص أسماء الأدوار (اختياري)"):
            floor_names = []
            for idx in range(int(num_floors)):
                fname = st.text_input(
                    f"اسم الدور {idx + 1}:",
                    value=default_floor_name(idx),
                    key=f"new_floor_name_{idx}",
                )
                floor_names.append(fname.strip() or default_floor_name(idx))

        if st.button("ابدأ المشروع الآن", type="primary", use_container_width=True):
            st.session_state["project"] = {
                "name": proj_name.strip() or "مشروع بدون اسم",
                "client": client_name.strip(),
                "currency": currency.strip() or "ر.س",
                "cement_unit": CEMENT_UNIT_OPTIONS[0],
                "floors": floor_names,
                "unit_prices": {},
            }
            st.session_state["floor_totals"] = {}
            st.session_state["page"] = "workspace"
            st.rerun()

    with col_resume:
        st.markdown('<div class="welcome-card"><h3>متابعة مشروع قديم</h3><p>ارفع ملف حفظ المشروع (<code>.json</code>) لاسترجاع إعداداتك والأدوار والأسعار.</p></div>', unsafe_allow_html=True)
        uploaded_proj = st.file_uploader("ارفع ملف المشروع المحفوظ (.json)", key="resume_proj_uploader")

        if uploaded_proj is not None:
            if not uploaded_proj.name.lower().endswith(".json"):
                st.error("يرجى اختيار ملف بامتداد .json فقط.")
            else:
                try:
                    data = json.loads(uploaded_proj.getvalue().decode("utf-8"))
                    if "name" in data and "floors" in data:
                        data.setdefault("cement_unit", CEMENT_UNIT_OPTIONS[0])
                        data.setdefault("unit_prices", {})
                        st.success(f"تم قراءة المشروع: **{data['name']}** ({len(data['floors'])} أدوار)")
                        if st.button("فتح المشروع والمتابعة", type="primary", use_container_width=True):
                            st.session_state["project"] = data
                            st.session_state["floor_totals"] = data.get("saved_floor_totals", {})
                            st.session_state["page"] = "workspace"
                            st.rerun()
                    else:
                        st.error("ملف المشروع غير مكتمل أو غير صالح.")
                except Exception as e:
                    st.error(f"تعذر قراءة ملف المشروع: {e}")


# =========================================================
# 2. محتوى تبويب الدور الواحد
# =========================================================
def render_floor_tab(floor_idx: int, floor_name: str):
    pfx = f"f{floor_idx}"
    st.subheader(f"حصر كميات: {floor_name}")

    current_cement_unit = st.session_state["project"].get("cement_unit", CEMENT_UNIT_OPTIONS[0])
    if floor_idx == 0:
        cu_idx = CEMENT_UNIT_OPTIONS.index(current_cement_unit) if current_cement_unit in CEMENT_UNIT_OPTIONS else 0
        cu_col, _ = st.columns([1.4, 2.6])
        with cu_col:
            selected_cement_unit = st.selectbox(
                "وحدة حساب الأسمنت (تُطبّق تلقائياً على كامل المشروع):",
                options=CEMENT_UNIT_OPTIONS,
                index=cu_idx,
                key="global_cement_unit_sel",
            )
        st.session_state["project"]["cement_unit"] = selected_cement_unit
        cement_unit = selected_cement_unit
    else:
        cement_unit = current_cement_unit
        st.caption(f"وحدة الأسمنت المعتمدة لكامل المشروع: **{cement_unit}** (يمكن تعديلها من التبويب الأول).")

    with st.expander(f"معطيات الارتفاع والطوب واللياسة والدهان والسيراميك والوزرات لـ ({floor_name})", expanded=True):
        h1, h2, h3, h4, h5 = st.columns(5)
        with h1:
            floor_h = st.number_input("الارتفاع الكلي (م)", min_value=0.5, value=3.20, step=0.05, format="%.2f", key=f"{pfx}_fh")
        with h2:
            slab_ded = st.number_input("خصم البلاطة (م)", min_value=0.0, value=0.20, step=0.02, format="%.2f", key=f"{pfx}_sd")
        with h3:
            bot_ded = st.number_input("خصم السفلي (م)", min_value=0.0, value=0.10, step=0.02, format="%.2f", key=f"{pfx}_bd")
        with h4:
            net_wall_h = max(0.0, floor_h - slab_ded - bot_ded)
            st.metric("الارتفاع الصافي (م)", f"{net_wall_h:.2f} م")
        with h5:
            ext_h = st.number_input("الارتفاع الخارجي (م)", min_value=0.1, value=3.20, step=0.05, format="%.2f", key=f"{pfx}_eh")

        b1, b2, b3 = st.columns(3)
        with b1:
            b_len = st.number_input("طول الطوبة (م)", min_value=0.05, value=0.40, step=0.05, format="%.2f", key=f"{pfx}_bl")
        with b2:
            b_h = st.number_input("ارتفاع الطوبة (م)", min_value=0.05, value=0.20, step=0.05, format="%.2f", key=f"{pfx}_bh")
        with b3:
            b_waste = st.number_input("هدر الطوب (%)", min_value=0.0, value=10.0, step=1.0, key=f"{pfx}_bw")

        pl1, pl2, pl3, pl4, pl5, pl6 = st.columns(6)
        with pl1:
            int_pt = st.number_input("سمك لياسة داخلية (م)", min_value=0.001, value=0.015, step=0.001, format="%.3f", key=f"{pfx}_ipt")
        with pl2:
            ext_pt = st.number_input("سمك لياسة خارجية (م)", min_value=0.001, value=0.020, step=0.001, format="%.3f", key=f"{pfx}_ept")
        with pl3:
            sand_r = st.number_input("نسبة الرمل (1:X)", min_value=0.5, value=4.0, step=0.5, format="%.1f", key=f"{pfx}_sr")
        with pl4:
            int_pw = st.number_input("هدر لياسة داخلية %", min_value=0.0, value=10.0, step=1.0, key=f"{pfx}_ipw")
        with pl5:
            ext_pw = st.number_input("هدر لياسة خارجية %", min_value=0.0, value=10.0, step=1.0, key=f"{pfx}_epw")
        with pl6:
            dry_f = st.number_input("معامل المونة الجافة", min_value=1.0, value=1.25, step=0.05, format="%.2f", key=f"{pfx}_df")

        pa1, pa2, pa3, pa4, pa5, pa6 = st.columns(6)
        with pa1:
            int_cov = st.number_input("فرد دهان داخلي (م²/لتر)", min_value=0.5, value=10.0, step=0.5, format="%.1f", key=f"{pfx}_icov")
        with pa2:
            int_coats = st.number_input("أوجه دهان داخلي", min_value=1, value=2, step=1, key=f"{pfx}_icoat")
        with pa3:
            int_p_waste = st.number_input("هدر دهان داخلي %", min_value=0.0, value=5.0, step=1.0, key=f"{pfx}_ipwst")
        with pa4:
            ext_cov = st.number_input("فرد دهان خارجي (م²/لتر)", min_value=0.5, value=8.0, step=0.5, format="%.1f", key=f"{pfx}_ecov")
        with pa5:
            ext_coats = st.number_input("أوجه دهان خارجي", min_value=1, value=2, step=1, key=f"{pfx}_ecoat")
        with pa6:
            ext_p_waste = st.number_input("هدر دهان خارجي %", min_value=0.0, value=10.0, step=1.0, key=f"{pfx}_epwst")

        # --- معطيات أنواع السيراميك ---
        st.markdown("---")
        st.markdown("**معطيات أنواع السيراميك (الأرضيات):**")
        nc_col, _ = st.columns([1.2, 2.8])
        with nc_col:
            num_ceramic_types = st.number_input(
                "عدد أنواع السيراميك:", min_value=1, max_value=20, value=2, step=1, key=f"{pfx}_nceramics"
            )

        ceramic_types_map = {}
        for c_idx in range(int(num_ceramic_types)):
            cc1, cc2, cc3, cc4 = st.columns([1.8, 1.0, 1.0, 1.0])
            default_c_name = "بورسلان 60×60" if c_idx == 0 else ("سيراميك 40×40" if c_idx == 1 else f"سيراميك {c_idx + 1}")
            with cc1:
                c_name = st.text_input(f"اسم السيراميك {c_idx + 1}:", value=default_c_name, key=f"{pfx}_cname_{c_idx}")
            with cc2:
                c_len = st.number_input(f"طول {c_idx + 1} (م)", min_value=0.05, value=0.60 if c_idx == 0 else 0.40, step=0.05, format="%.2f", key=f"{pfx}_clen_{c_idx}")
            with cc3:
                c_wid = st.number_input(f"عرض {c_idx + 1} (م)", min_value=0.05, value=0.60 if c_idx == 0 else 0.40, step=0.05, format="%.2f", key=f"{pfx}_cwid_{c_idx}")
            with cc4:
                c_thk = st.number_input(f"سمك {c_idx + 1} (م)", min_value=0.001, value=0.010, step=0.001, format="%.3f", key=f"{pfx}_cthk_{c_idx}")
            clean_c_name = c_name.strip() or f"سيراميك {c_idx + 1}"
            ceramic_types_map[clean_c_name] = {"length": c_len, "width": c_wid, "thickness": c_thk}

        # --- معطيات أنواع الوزرات ---
        st.markdown("---")
        st.markdown("**معطيات أنواع الوزرات (النعلات):**")
        ns_col, _ = st.columns([1.2, 2.8])
        with ns_col:
            num_skirting_types = st.number_input(
                "عدد أنواع الوزرات:", min_value=1, max_value=20, value=1, step=1, key=f"{pfx}_nskirtings"
            )

        skirting_types_map = {}
        for s_idx in range(int(num_skirting_types)):
            sc1, sc2, sc3, sc4 = st.columns([1.8, 1.0, 1.0, 1.0])
            default_s_name = "وزرة بورسلان 60×10" if s_idx == 0 else f"وزرة {s_idx + 1}"
            with sc1:
                s_name = st.text_input(f"اسم الوزرة {s_idx + 1}:", value=default_s_name, key=f"{pfx}_sname_{s_idx}")
            with sc2:
                s_len = st.number_input(f"طول الوزرة {s_idx + 1} (م)", min_value=0.05, value=0.60, step=0.05, format="%.2f", key=f"{pfx}_slen_{s_idx}")
            with sc3:
                s_wid = st.number_input(f"ارتفاع/عرض الوزرة {s_idx + 1} (م)", min_value=0.02, value=0.10, step=0.01, format="%.2f", key=f"{pfx}_swid_{s_idx}")
            with sc4:
                s_thk = st.number_input(f"سمك الوزرة {s_idx + 1} (م)", min_value=0.001, value=0.010, step=0.001, format="%.3f", key=f"{pfx}_sthk_{s_idx}")
            clean_s_name = s_name.strip() or f"وزرة {s_idx + 1}"
            skirting_types_map[clean_s_name] = {"length": s_len, "width": s_wid, "thickness": s_thk}

    uploaded_dxf = st.file_uploader(f"ارفع ملف DXF الخاص بـ ({floor_name})", key=f"{pfx}_dxf_up")

    if uploaded_dxf is None:
        st.info(f"ارفع ملف `.dxf` لـ **{floor_name}** لبدء التوليد والحساب.")
        return

    if not uploaded_dxf.name.lower().endswith(".dxf"):
        st.error("يرجى اختيار ملف بامتداد .dxf فقط.")
        return

    try:
        parsed = parse_dxf_bytes(uploaded_dxf.getvalue())
        detected_unit_label = parsed["unit_label"]
        detected_scale = parsed["unit_scale"]
        layer_stats = parsed["layer_stats"]

        u1, u2 = st.columns([1.2, 2.0])
        with u1:
            st.metric("وحدة الملف ($INSUNITS)", detected_unit_label)
        with u2:
            unit_options = [
                ("متر (m -> m)", 1.0),
                ("سنتيمتر (cm -> m)", 0.01),
                ("ملليمتر (mm -> m)", 0.001),
                ("قدم (ft -> m)", 0.3048),
                ("بوصة (in -> m)", 0.0254),
            ]
            default_idx = 0
            for idx, (_, sc) in enumerate(unit_options):
                if abs(sc - detected_scale) < 1e-9:
                    default_idx = idx
                    break
            unit_choice = st.selectbox(
                "تأكيد وحدة القياس للحساب:",
                options=unit_options,
                format_func=lambda x: x[0],
                index=default_idx,
                key=f"{pfx}_unit_sel",
            )
            unit_scale = unit_choice[1]

        all_layers = sorted(layer_stats.keys())

        # ---------------------------------------------------------
        # 1. أنواع الجدران (متعدد الأنواع مع التسمية والسماكة)
        # ---------------------------------------------------------
        st.divider()
        st.markdown("**1. أنواع الجدران (طبقات السنترلاين):**")
        nw_col, _ = st.columns([1.2, 2.8])
        with nw_col:
            num_wall_types = st.number_input(
                "عدد أنواع الجدران:", min_value=1, max_value=20, value=1, step=1, key=f"{pfx}_nwalls"
            )

        wall_types_input = []
        for k in range(int(num_wall_types)):
            wc1, wc2, wc3 = st.columns([1.4, 2.2, 1.0])
            with wc1:
                w_name = st.text_input(
                    f"تسمية الجدار (نوع {k + 1}):",
                    value=f"جدار {k + 1}",
                    key=f"{pfx}_wname_{k}",
                )
            with wc2:
                w_layers = st.multiselect(
                    f"طبقة السنترلاين ({w_name}):",
                    options=all_layers,
                    default=[],
                    key=f"{pfx}_wlayers_{k}",
                )
            with wc3:
                w_thick = st.number_input(
                    f"سماكة {w_name} (م)",
                    min_value=0.05,
                    value=0.20,
                    step=0.05,
                    format="%.2f",
                    key=f"{pfx}_wthick_{k}",
                )
            wall_types_input.append(
                {
                    "name": w_name.strip() or f"جدار {k + 1}",
                    "layers": w_layers,
                    "thickness": w_thick,
                }
            )

        cl_len_m, auto_int_len_m, auto_ext_len_m, merged_cl_geom, wall_geom, per_wall_results = generate_walls_from_types(
            layer_stats, wall_types_input, unit_scale
        )
        main_wall_t = wall_types_input[0]["thickness"] if wall_types_input else 0.20

        if cl_len_m > 0:
            g1, g2, g3 = st.columns(3)
            g1.metric("إجمالي طول السنترلاين (للطوب)", f"{cl_len_m:.2f} م")
            g2.metric("طول الجدار الداخلي (مولّد)", f"{auto_int_len_m:.2f} م")
            g3.metric("طول الجدار الخارجي (مولّد)", f"{auto_ext_len_m:.2f} م")

        # ---------------------------------------------------------
        # 2. الفتحات (متعدد الأنواع مع التسمية للأبواب والشبابيك)
        # ---------------------------------------------------------
        st.divider()
        st.markdown("**2. خصم الفتحات (الأبواب والشبابيك):**")
        cnt1, cnt2 = st.columns(2)
        with cnt1:
            num_door_types = st.number_input("عدد أنواع الأبواب:", min_value=1, max_value=20, value=1, step=1, key=f"{pfx}_ndoors")
        with cnt2:
            num_win_types = st.number_input("عدد أنواع الشبابيك:", min_value=1, max_value=20, value=1, step=1, key=f"{pfx}_nwins")

        all_door_layers = []
        total_ext_doors_m2 = 0.0
        total_int_doors_m2 = 0.0

        for i in range(int(num_door_types)):
            dc0, dc1, dc2, dc3, dc4 = st.columns([1.2, 1.8, 1.1, 0.9, 0.9])
            with dc0:
                d_name = st.text_input(f"تسمية الباب {i + 1}:", value=f"باب {i + 1}", key=f"{pfx}_dname_{i}")
            with dc1:
                d_layers = st.multiselect(f"طبقة دايمنشن ({d_name}):", options=all_layers, default=[], key=f"{pfx}_dl_{i}")
            with dc2:
                d_loc = st.selectbox(f"موقع {d_name}:", options=["خارجي", "داخلي (بين الغرف)"], index=0, key=f"{pfx}_dloc_{i}")
            with dc3:
                d_h = st.number_input(f"ارتفاع {d_name} (م)", min_value=0.05, value=2.10, step=0.05, format="%.2f", key=f"{pfx}_dh_{i}")
            d_w_m, d_ded_m2, d_cnt = calc_opening_from_dim_layers(layer_stats, d_layers, unit_scale, d_h)
            with dc4:
                st.metric(f"خصم {d_name}", f"{d_ded_m2:.2f} م²", help=f"العدد: {d_cnt} | العرض: {d_w_m:.2f} م")
            all_door_layers.extend(d_layers)
            if d_loc == "خارجي":
                total_ext_doors_m2 += d_ded_m2
            else:
                total_int_doors_m2 += d_ded_m2

        all_window_layers = []
        total_windows_m2 = 0.0

        for j in range(int(num_win_types)):
            wc0, wc1, wc2, wc3 = st.columns([1.3, 2.2, 0.9, 0.9])
            with wc0:
                w_name_op = st.text_input(f"تسمية الشباك {j + 1}:", value=f"شباك {j + 1}", key=f"{pfx}_wopname_{j}")
            with wc1:
                w_layers = st.multiselect(f"طبقة دايمنشن ({w_name_op}):", options=all_layers, default=[], key=f"{pfx}_wl_{j}")
            with wc2:
                w_h = st.number_input(f"ارتفاع {w_name_op} (م)", min_value=0.05, value=1.20, step=0.05, format="%.2f", key=f"{pfx}_wh_{j}")
            w_w_m, w_ded_m2, w_cnt = calc_opening_from_dim_layers(layer_stats, w_layers, unit_scale, w_h)
            with wc3:
                st.metric(f"خصم {w_name_op}", f"{w_ded_m2:.2f} م²", help=f"العدد: {w_cnt} | العرض: {w_w_m:.2f} م")
            all_window_layers.extend(w_layers)
            total_windows_m2 += w_ded_m2

        unique_door_layers = list(dict.fromkeys(all_door_layers))
        unique_window_layers = list(dict.fromkeys(all_window_layers))

        if cl_len_m > 0 and wall_geom is not None:
            rooms = extract_rooms_from_walls(wall_geom)

            # خيارات تصنيف الفراغات (مقروءة قبل الرسم لتمكين التعديل من الرسم والجدول معاً)
            st.divider()
            sc1, sc2 = st.columns([1.2, 2.2])
            with sc1:
                scale_options = {
                    "تلقائي (ملائم للشاشة)": None,
                    "1:20 (تفصيلي)": 20,
                    "1:25": 25,
                    "1:50 (معماري قياسي)": 50,
                    "1:100": 100,
                    "1:200": 200,
                }
                sel_scale_lbl = st.selectbox("مقياس الرسم للعرض:", options=list(scale_options.keys()), index=3, key=f"{pfx}_scale")
                sel_scale_denom = scale_options[sel_scale_lbl]
            with sc2:
                extra_cats_txt = st.text_input(
                    "إضافة تصنيفات فراغات أخرى (افصل بينها بفاصلة):",
                    value="",
                    placeholder="مثال: مجلس، ممر، مستودع، غرفة غسيل",
                    key=f"{pfx}_extra_cats",
                )

            extra_cats = [x.strip() for x in extra_cats_txt.replace("،", ",").split(",") if x.strip()]
            room_cat_options = list(dict.fromkeys(DEFAULT_ROOM_CATEGORIES + extra_cats))

            # تهيئة حالة تصنيفات الفراغات في Session State
            cat_state_key = f"{pfx}_room_cats_state"
            ed_ver_key = f"{pfx}_room_ed_ver"
            if ed_ver_key not in st.session_state:
                st.session_state[ed_ver_key] = 0
            if cat_state_key not in st.session_state:
                st.session_state[cat_state_key] = {}

            room_cats = st.session_state[cat_state_key]
            for r in rooms:
                if r["id"] not in room_cats or room_cats[r["id"]] not in room_cat_options:
                    room_cats[r["id"]] = room_cat_options[0]

            # إعطاء نفس الرقم للأسماء المتشابهة
            assign_shared_room_numbers(rooms, room_cats, room_cat_options[0])

            # عرض الرسم التفاعلي (مع إمكانية النقر على أي فراغ لتعديله)
            clicked_room_id = None
            if PLOTLY_AVAILABLE:
                door_rects = build_opening_rectangles(layer_stats, unique_door_layers, unit_scale, main_wall_t, merged_centerlines=merged_cl_geom)
                window_rects = build_opening_rectangles(layer_stats, unique_window_layers, unit_scale, main_wall_t, merged_centerlines=merged_cl_geom)
                fig = build_walls_preview_figure(
                    merged_cl_geom,
                    wall_geom,
                    door_rects=door_rects,
                    window_rects=window_rects,
                    rooms=rooms,
                    wall_thickness_m=main_wall_t,
                    scale_denom=sel_scale_denom,
                    floor_title=floor_name,
                )
                try:
                    chart_event = st.plotly_chart(
                        fig,
                        use_container_width=(sel_scale_denom is None),
                        on_select="rerun",
                        selection_mode="points",
                        key=f"{pfx}_plotly_interactive",
                    )
                    if chart_event and getattr(chart_event, "selection", None):
                        pts = chart_event.selection.get("points", [])
                        for pt in pts:
                            cd = pt.get("customdata")
                            if cd is not None:
                                clicked_room_id = int(cd)
                                break
                except TypeError:
                    # في حال كانت نسخة Streamlit قديمة لا تدعم on_select
                    st.plotly_chart(fig, use_container_width=(sel_scale_denom is None))

            # شريط التعديل السريع عند النقر على فراغ من داخل الرسم
            if clicked_room_id is not None:
                target_room = next((r for r in rooms if r["id"] == clicked_room_id), None)
                if target_room is not None:
                    with st.container(border=True):
                        st.markdown(
                            f"**تعديل الفراغ المختار من الرسم:** "
                            f"الرقم الحالي: **{target_room['display_num']}** | "
                            f"التصنيف الحالي: **{target_room['cat']}** | "
                            f"المساحة: **{target_room['area_m2']} م²**"
                        )
                        qc1, qc2 = st.columns([2.2, 1.0])
                        cur_idx = room_cat_options.index(target_room["cat"]) if target_room["cat"] in room_cat_options else 0
                        with qc1:
                            new_cat_choice = st.selectbox(
                                "اختر التصنيف الجديد لهذا الفراغ:",
                                options=room_cat_options,
                                index=cur_idx,
                                key=f"{pfx}_quick_sel_{clicked_room_id}",
                            )
                        with qc2:
                            st.write("")
                            st.write("")
                            if st.button("تطبيق التعديل", type="primary", use_container_width=True, key=f"{pfx}_quick_apply_{clicked_room_id}"):
                                st.session_state[cat_state_key][clicked_room_id] = new_cat_choice
                                st.session_state[ed_ver_key] += 1
                                st.rerun()

            floor_ceramic_totals = {cname: 0.0 for cname in ceramic_types_map.keys()}
            floor_skirting_totals = {sname: 0.0 for sname in skirting_types_map.keys()}

            # ---------------------------------------------------------
            # 3. جدول تصنيف الفراغات + جدول السيراميك + جدول الوزرات
            # ---------------------------------------------------------
            if rooms:
                st.divider()
                st.subheader(f"3. تصنيف الفراغات وحساب السيراميك والوزرات ({floor_name})")
                st.caption("ملاحظة: الفراغات التي تحمل نفس التصنيف تأخذ تلقائياً نفس الرقم على الرسم وفي الجداول. يمكنك التعديل من الرسم أو من الجدول أدناه.")

                # أ) جدول تصنيف الفراغات
                st.markdown("**أ) جدول تصنيف الفراغات:**")
                rooms_base_df = pd.DataFrame(
                    [
                        {
                            "التصنيف": r["cat"],
                            "المحيط (م)": r["perimeter_m"],
                            "المساحة الصافية (م²)": r["area_m2"],
                            "رقم الفراغ": r["display_num"],
                        }
                        for r in rooms
                    ]
                )
                edited_rooms_df = st.data_editor(
                    rooms_base_df,
                    use_container_width=True,
                    hide_index=True,
                    disabled=["رقم الفراغ", "المساحة الصافية (م²)", "المحيط (م)"],
                    column_config={
                        "التصنيف": st.column_config.SelectboxColumn(
                            "التصنيف",
                            options=room_cat_options,
                            required=True,
                        )
                    },
                    key=f"{pfx}_rooms_cat_editor_{st.session_state[ed_ver_key]}",
                )

                # مزامنة أي تعديل تم في الجدول مع الرسم والأرقام المشتركة
                changed_in_table = False
                new_cats_list = edited_rooms_df["التصنيف"].tolist()
                for r, new_c in zip(rooms, new_cats_list):
                    if str(new_c) != str(room_cats.get(r["id"])):
                        room_cats[r["id"]] = str(new_c)
                        changed_in_table = True

                if changed_in_table:
                    st.session_state[cat_state_key] = room_cats
                    st.rerun()

                # ب) جدول السيراميك (الأرضيات)
                st.markdown("**ب) جدول السيراميك (اختر نوع السيراميك المدخل في المعطيات لكل فراغ):**")
                ceramic_options = list(ceramic_types_map.keys()) + ["بدون سيراميك"]
                ceramic_base_df = pd.DataFrame(
                    {
                        "نسبة الهدر (%)": [10.0] * len(rooms),
                        "نوع السيراميك": [ceramic_options[0]] * len(rooms),
                        "المساحة الصافية (م²)": [r["area_m2"] for r in rooms],
                        "التصنيف": [r["cat"] for r in rooms],
                        "رقم الفراغ": [r["display_num"] for r in rooms],
                    }
                )
                edited_ceramic_df = st.data_editor(
                    ceramic_base_df,
                    use_container_width=True,
                    hide_index=True,
                    disabled=["رقم الفراغ", "التصنيف", "المساحة الصافية (م²)"],
                    column_config={
                        "نوع السيراميك": st.column_config.SelectboxColumn(
                            "نوع السيراميك",
                            options=ceramic_options,
                            required=True,
                        ),
                        "نسبة الهدر (%)": st.column_config.NumberColumn(
                            "نسبة الهدر (%)", min_value=0.0, max_value=50.0, step=1.0, format="%.1f"
                        ),
                    },
                    key=f"{pfx}_ceramic_editor",
                )

                calc_cer_df = edited_ceramic_df.copy()
                calc_cer_df["المساحة الصافية (م²)"] = pd.to_numeric(calc_cer_df["المساحة الصافية (م²)"], errors="coerce").fillna(0.0)
                calc_cer_df["نسبة الهدر (%)"] = pd.to_numeric(calc_cer_df["نسبة الهدر (%)"], errors="coerce").fillna(0.0)
                calc_cer_df["المساحة مع الهدر (م²)"] = calc_cer_df.apply(
                    lambda r: 0.0
                    if str(r["نوع السيراميك"]) == "بدون سيراميك"
                    else round(float(r["المساحة الصافية (م²)"]) * (1.0 + float(r["نسبة الهدر (%)"]) / 100.0), 2),
                    axis=1,
                )

                cer_summary_rows = []
                for cname, grp in calc_cer_df[calc_cer_df["نوع السيراميك"] != "بدون سيراميك"].groupby("نوع السيراميك"):
                    dims = ceramic_types_map.get(cname, {"length": 0.60, "width": 0.60, "thickness": 0.010})
                    tile_area = max(dims["length"] * dims["width"], 0.0001)
                    net_a = round(float(grp["المساحة الصافية (م²)"].sum()), 2)
                    gross_a = round(float(grp["المساحة مع الهدر (م²)"].sum()), 2)
                    tiles_cnt = round_up_if_fraction(gross_a / tile_area)
                    floor_ceramic_totals[str(cname)] = gross_a
                    cer_summary_rows.append(
                        {
                            "نوع السيراميك": cname,
                            "الأبعاد (م)": f"{dims['length']:.2f} × {dims['width']:.2f} × {dims['thickness']:.3f}",
                            "عدد الفراغات": int(len(grp)),
                            "المساحة الصافية (م²)": net_a,
                            "المساحة مع الهدر (م²)": gross_a,
                            "عدد الحبات (مقرب لأعلى)": tiles_cnt,
                        }
                    )

                if cer_summary_rows:
                    cer_summary_df = pd.DataFrame(cer_summary_rows)
                    st.markdown(f"**ملخص كميات السيراميك ({floor_name}):**")
                    render_rtl_table(cer_summary_df)
                    st.download_button(
                        label=f"تحميل ملخص سيراميك {floor_name} (CSV)",
                        data=cer_summary_df.to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"ceramic_{floor_idx + 1}.csv",
                        mime="text/csv",
                        key=f"{pfx}_dl_ceramic_csv",
                    )

                # ج) جدول الوزرات
                st.markdown("**ج) جدول الوزرات (اختر نوع الوزرة المدخل في المعطيات لكل فراغ):**")
                skirting_options = list(skirting_types_map.keys()) + ["بدون وزرة"]
                skirting_base_df = pd.DataFrame(
                    {
                        "نسبة الهدر (%)": [10.0] * len(rooms),
                        "نوع الوزرة": [skirting_options[0]] * len(rooms),
                        "المحيط (م)": [r["perimeter_m"] for r in rooms],
                        "التصنيف": [r["cat"] for r in rooms],
                        "رقم الفراغ": [r["display_num"] for r in rooms],
                    }
                )
                edited_skirting_df = st.data_editor(
                    skirting_base_df,
                    use_container_width=True,
                    hide_index=True,
                    disabled=["رقم الفراغ", "التصنيف", "المحيط (م)"],
                    column_config={
                        "نوع الوزرة": st.column_config.SelectboxColumn(
                            "نوع الوزرة",
                            options=skirting_options,
                            required=True,
                        ),
                        "نسبة الهدر (%)": st.column_config.NumberColumn(
                            "نسبة الهدر (%)", min_value=0.0, max_value=50.0, step=1.0, format="%.1f"
                        ),
                    },
                    key=f"{pfx}_skirting_editor",
                )

                calc_sk_df = edited_skirting_df.copy()
                calc_sk_df["المحيط (م)"] = pd.to_numeric(calc_sk_df["المحيط (م)"], errors="coerce").fillna(0.0)
                calc_sk_df["نسبة الهدر (%)"] = pd.to_numeric(calc_sk_df["نسبة الهدر (%)"], errors="coerce").fillna(0.0)
                calc_sk_df["الطول مع الهدر (م)"] = calc_sk_df.apply(
                    lambda r: 0.0
                    if str(r["نوع الوزرة"]) == "بدون وزرة"
                    else round(float(r["المحيط (م)"]) * (1.0 + float(r["نسبة الهدر (%)"]) / 100.0), 2),
                    axis=1,
                )

                sk_summary_rows = []
                for sname, grp in calc_sk_df[calc_sk_df["نوع الوزرة"] != "بدون وزرة"].groupby("نوع الوزرة"):
                    dims = skirting_types_map.get(sname, {"length": 0.60, "width": 0.10, "thickness": 0.010})
                    net_l = round(float(grp["المحيط (م)"].sum()), 2)
                    gross_l = round(float(grp["الطول مع الهدر (م)"].sum()), 2)
                    sk_area = round(gross_l * dims["width"], 2)
                    sk_pieces = round_up_if_fraction(gross_l / max(dims["length"], 0.01))
                    floor_skirting_totals[str(sname)] = gross_l
                    sk_summary_rows.append(
                        {
                            "نوع الوزرة": sname,
                            "الأبعاد (م)": f"{dims['length']:.2f} × {dims['width']:.2f} × {dims['thickness']:.3f}",
                            "عدد الفراغات": int(len(grp)),
                            "الطول الصافي (م.ط)": net_l,
                            "الطول مع الهدر (م.ط)": gross_l,
                            "المساحة المكافئة (م²)": sk_area,
                            "عدد الحبات (مقرب لأعلى)": sk_pieces,
                        }
                    )

                if sk_summary_rows:
                    sk_summary_df = pd.DataFrame(sk_summary_rows)
                    st.markdown(f"**ملخص كميات الوزرات ({floor_name}):**")
                    render_rtl_table(sk_summary_df)
                    st.download_button(
                        label=f"تحميل ملخص وزرات {floor_name} (CSV)",
                        data=sk_summary_df.to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"skirting_{floor_idx + 1}.csv",
                        mime="text/csv",
                        key=f"{pfx}_dl_skirting_csv",
                    )

            # ---------------------------------------------------------
            # 4. جدول معطيات وحساب الطوب واللياسة والدهان
            # ---------------------------------------------------------
            st.divider()
            ext_openings_m2 = round(total_ext_doors_m2 + total_windows_m2, 2)
            bricks_deduction_m2 = round(ext_openings_m2 + total_int_doors_m2, 2)
            internal_deduction_m2 = round(ext_openings_m2 + (total_int_doors_m2 * 2.0), 2)
            external_deduction_m2 = ext_openings_m2

            dxf_rows = []
            first_wall_deducted = False
            for wr in per_wall_results:
                if wr["length_m"] > 0:
                    ded_val = bricks_deduction_m2 if not first_wall_deducted else 0.0
                    first_wall_deducted = True
                    dxf_rows.append(
                        {
                            "خصم الفتحات (م²)": ded_val,
                            "الطول (م)": wr["length_m"],
                            "النوع": "طوب (سنتر لاين)",
                            "البند": f"طوب — {wr['name']} ({wr['thickness']:.2f} م)",
                        }
                    )

            dxf_rows.extend(
                [
                    {"خصم الفتحات (م²)": internal_deduction_m2, "الطول (م)": auto_int_len_m, "النوع": "جدار داخلي", "البند": "الجدار الداخلي (مولّد تلقائياً)"},
                    {"خصم الفتحات (م²)": external_deduction_m2, "الطول (م)": auto_ext_len_m, "النوع": "جدار خارجي", "البند": "الجدار الخارجي (مولّد تلقائياً)"},
                ]
            )

            st.markdown("**4. جدول معطيات الطوب واللياسة والدهان (قابل للتعديل اليدوي — البند على اليمين):**")
            edited_df = st.data_editor(
                pd.DataFrame(dxf_rows),
                num_rows="dynamic",
                use_container_width=True,
                hide_index=True,
                key=f"{pfx}_editor",
            )

            result_df = calculate_boq(
                edited_df, net_wall_h, ext_h, b_len, b_h, b_waste,
                int_pt, ext_pt, sand_r, cement_unit, int_pw, ext_pw, dry_f,
                int_cov, int_coats, int_p_waste, ext_cov, ext_coats, ext_p_waste,
            )

            unit_tag = "شوال" if cement_unit.startswith("شوال") else "طن"
            stages_df = result_df[
                [
                    "البند", "النوع", "الطول (م)", "الارتفاع المعتمد (م)",
                    "المساحة قبل حذف الفتحات (م²)", "خصم الفتحات (م²)", "المساحة النهائية بعد حذف الفتحات (م²)",
                    "عدد الطوب (بدون هدر)", "عدد الطوب النهائي (مع الهدر)",
                    "لياسة داخلية (م²)", f"أسمنت لياسة داخلية ({unit_tag})", "رمل لياسة داخلية (م³)",
                    "لياسة خارجية (م²)", f"أسمنت لياسة خارجية ({unit_tag})", "رمل لياسة خارجية (م³)",
                    "مساحة دهان داخلي (م²)", "دهان داخلي (لتر)",
                    "مساحة دهان خارجي (م²)", "دهان خارجي (لتر)",
                ]
            ]

            st.markdown(f"**جدول الحساب التفصيلي لـ ({floor_name}):**")
            render_rtl_table(stages_df)

            st.download_button(
                label=f"تحميل جدول كميات {floor_name} (CSV)",
                data=stages_df.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"boq_{floor_idx + 1}.csv",
                mime="text/csv",
                key=f"{pfx}_dl_csv",
            )

            enable_stage_round = st.checkbox(
                f"تفعيل التقريب لأعلى لجدول الحساب التفصيلي ({floor_name}) — أي كسر يُقرّب للأعلى",
                value=False,
                key=f"{pfx}_stage_round_cb",
            )
            if enable_stage_round:
                rounded_stages_df = build_rounded_table(stages_df)
                render_rtl_table(rounded_stages_df)
                st.download_button(
                    label=f"تحميل جدول {floor_name} بعد التقريب (CSV)",
                    data=rounded_stages_df.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"boq_rounded_{floor_idx + 1}.csv",
                    mime="text/csv",
                    key=f"{pfx}_dl_rounded_csv",
                )

            floor_totals = extract_floor_totals(
                result_df,
                cement_unit,
                ceramic_items=floor_ceramic_totals,
                skirting_items=floor_skirting_totals,
            )
            st.session_state["floor_totals"][floor_name] = floor_totals

            st.divider()
            st.markdown(f"**ملخص مواد ({floor_name}) — شامل السيراميك والوزرات:**")
            floor_mat_df = totals_to_materials_df(floor_totals, cement_unit)
            render_rtl_table(floor_mat_df)

            enable_mat_round = st.checkbox(
                f"تفعيل التقريب لأعلى لجدول مواد ({floor_name})",
                value=False,
                key=f"{pfx}_mat_round_cb",
            )
            if enable_mat_round:
                floor_mat_rounded_df = floor_mat_df.copy()
                floor_mat_rounded_df["العدد [مقرب لأعلى]"] = (
                    pd.to_numeric(floor_mat_rounded_df["العدد"], errors="coerce")
                    .fillna(0.0)
                    .apply(round_up_if_fraction)
                    .astype(int)
                )
                render_rtl_table(floor_mat_rounded_df)
                st.download_button(
                    label=f"تحميل مواد {floor_name} بعد التقريب (CSV)",
                    data=floor_mat_rounded_df.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"materials_rounded_{floor_idx + 1}.csv",
                    mime="text/csv",
                    key=f"{pfx}_dl_mat_rounded_csv",
                )
        else:
            st.warning("اختر طبقة سنترلاين واحدة على الأقل في أنواع الجدران لبدء الحساب.")
    except Exception as e:
        st.error(f"تعذر قراءة ملف DXF: {e}")


# =========================================================
# 3. تبويب الملخص الإجمالي والتسعير للمشروع بالكامل
# =========================================================
def render_project_summary_tab(proj: dict):
    st.subheader(f"الملخص الإجمالي والتسعير — {proj['name']}")
    cement_unit = st.session_state["project"].get("cement_unit", CEMENT_UNIT_OPTIONS[0])
    unit_tag = "شوال" if cement_unit.startswith("شوال") else "طن"
    currency_label = proj["currency"]
    floors = proj["floors"]
    saved_totals = st.session_state.get("floor_totals", {})

    per_floor_rows = []
    grand = {
        "bricks": 0.0,
        "cement": 0.0,
        "sand": 0.0,
        "int_paint": 0.0,
        "ext_paint": 0.0,
        "int_plaster_m2": 0.0,
        "ext_plaster_m2": 0.0,
        "ceramic_items": {},
        "skirting_items": {},
    }

    for fname in floors:
        ft = saved_totals.get(fname)
        if ft:
            cer_sum = round(sum(float(v) for v in ft.get("ceramic_items", {}).values()), 2)
            sk_sum = round(sum(float(v) for v in ft.get("skirting_items", {}).values()), 2)
            per_floor_rows.append(
                {
                    "الدور": fname,
                    "الحالة": "تم الحساب",
                    "الطوب (مع الهدر)": ft["bricks"],
                    "لياسة داخلية (م²)": ft["int_plaster_m2"],
                    "لياسة خارجية (م²)": ft["ext_plaster_m2"],
                    f"الأسمنت ({unit_tag})": ft["cement"],
                    "الرمل (م³)": ft["sand"],
                    "دهان داخلي (لتر)": ft["int_paint"],
                    "دهان خارجي (لتر)": ft["ext_paint"],
                    "أرضيات/سيراميك (م²)": cer_sum,
                    "وزرات (م.ط)": sk_sum,
                }
            )
            for k in ("bricks", "cement", "sand", "int_paint", "ext_paint", "int_plaster_m2", "ext_plaster_m2"):
                grand[k] += float(ft.get(k, 0.0))
            for cname, qty in ft.get("ceramic_items", {}).items():
                grand["ceramic_items"][cname] = round(grand["ceramic_items"].get(cname, 0.0) + float(qty), 2)
            for sname, qty in ft.get("skirting_items", {}).items():
                grand["skirting_items"][sname] = round(grand["skirting_items"].get(sname, 0.0) + float(qty), 2)
        else:
            per_floor_rows.append(
                {
                    "الدور": fname,
                    "الحالة": "بانتظار رفع المخطط",
                    "الطوب (مع الهدر)": 0.0,
                    "لياسة داخلية (م²)": 0.0,
                    "لياسة خارجية (م²)": 0.0,
                    f"الأسمنت ({unit_tag})": 0.0,
                    "الرمل (م³)": 0.0,
                    "دهان داخلي (لتر)": 0.0,
                    "دهان خارجي (لتر)": 0.0,
                    "أرضيات/سيراميك (م²)": 0.0,
                    "وزرات (م.ط)": 0.0,
                }
            )

    st.markdown("**1. ملخص الكميات حسب الأدوار:**")
    render_rtl_table(pd.DataFrame(per_floor_rows))

    has_any_data = (
        grand["bricks"] > 0
        or grand["cement"] > 0
        or bool(grand["ceramic_items"])
        or bool(grand["skirting_items"])
    )
    if not has_any_data:
        st.info("لم يتم حساب أي دور بعد. انتقل إلى تبويبات الأدوار وارفع ملفات الـ DXF لتظهر الإجماليات هنا تلقائياً.")
        return

    st.divider()
    st.markdown("**2. جدول المواد الإجمالي للمشروع بالكامل (مرن حسب جميع المعطيات المدخلة):**")
    materials_df = totals_to_materials_df(grand, cement_unit)
    render_rtl_table(materials_df)

    enable_round = st.checkbox(
        "تفعيل التقريب لأعلى لجدول المواد الإجمالي (أي كسر يُقرّب للأعلى)",
        value=False,
        key="summary_rounding_cb",
    )

    if enable_round:
        materials_rounded_df = materials_df.copy()
        materials_rounded_df["العدد [مقرب لأعلى]"] = (
            pd.to_numeric(materials_rounded_df["العدد"], errors="coerce")
            .fillna(0.0)
            .apply(round_up_if_fraction)
            .astype(int)
        )
        render_rtl_table(materials_rounded_df)
        pricing_base_qty = materials_rounded_df["العدد [مقرب لأعلى]"].astype(float)
    else:
        pricing_base_qty = pd.to_numeric(materials_df["العدد"], errors="coerce").fillna(0.0)

    st.divider()
    st.markdown(f"**3. جدول تسعير المواد والتكلفة الإجمالية للمشروع ({currency_label}):**")

    saved_prices = proj.get("unit_prices", {})
    default_prices = [float(saved_prices.get(item, 0.0)) for item in materials_df["البند"].tolist()]

    price_editor_df = pd.DataFrame(
        {
            f"سعر الوحدة ({currency_label})": default_prices,
            "الوحدة": materials_df["الوحدة"].tolist(),
            "العدد": pricing_base_qty.tolist(),
            "البند": materials_df["البند"].tolist(),
        }
    )

    edited_prices_df = st.data_editor(
        price_editor_df,
        use_container_width=True,
        hide_index=True,
        disabled=["البند", "العدد", "الوحدة"],
        column_config={
            f"سعر الوحدة ({currency_label})": st.column_config.NumberColumn(
                f"سعر الوحدة ({currency_label})", min_value=0.0, step=0.5, format="%.2f"
            )
        },
        key="summary_pricing_editor",
    )

    unit_prices = pd.to_numeric(edited_prices_df[f"سعر الوحدة ({currency_label})"], errors="coerce").fillna(0.0)

    for item_name, up in zip(materials_df["البند"].tolist(), unit_prices.tolist()):
        st.session_state["project"].setdefault("unit_prices", {})[item_name] = float(up)

    line_totals = (pricing_base_qty.reset_index(drop=True) * unit_prices.reset_index(drop=True)).round(2)
    grand_total = round(float(line_totals.sum()), 2)

    final_pricing_df = pd.DataFrame(
        {
            "البند": materials_df["البند"].tolist(),
            "العدد": pricing_base_qty.tolist(),
            "الوحدة": materials_df["الوحدة"].tolist(),
            f"سعر الوحدة ({currency_label})": unit_prices.round(2).tolist(),
            f"الإجمالي ({currency_label})": line_totals.tolist(),
        }
    )
    total_row_df = pd.DataFrame(
        [
            {
                "البند": "المجموع النهائي للمشروع",
                "العدد": None,
                "الوحدة": "—",
                f"سعر الوحدة ({currency_label})": None,
                f"الإجمالي ({currency_label})": grand_total,
            }
        ]
    )
    final_pricing_with_total = pd.concat([final_pricing_df, total_row_df], ignore_index=True)

    render_rtl_table(final_pricing_with_total, highlight_last_row=True)
    st.metric(f"التكلفة الإجمالية للمواد ({currency_label})", f"{grand_total:,.2f} {currency_label}")

    st.download_button(
        label="تحميل جدول التسعير الإجمالي للمشروع (CSV)",
        data=final_pricing_with_total.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"boq_total_pricing_{proj['name']}.csv",
        mime="text/csv",
        key="dl_summary_pricing_csv",
    )


# =========================================================
# 4. صفحة العمل الرئيسية (Workspace)
# =========================================================
def render_workspace_page():
    proj = st.session_state["project"]

    top_c1, top_c2, top_c3 = st.columns([3.0, 1.2, 1.2])
    with top_c1:
        client_txt = f" — العميل: {proj['client']}" if proj.get("client") else ""
        st.title(f"مشروع: {proj['name']}{client_txt}")
    with top_c2:
        save_payload = dict(proj)
        save_payload["saved_floor_totals"] = st.session_state.get("floor_totals", {})
        st.download_button(
            label="حفظ المشروع (JSON)",
            data=json.dumps(save_payload, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name=f"{proj['name']}.json",
            mime="application/json",
            use_container_width=True,
        )
    with top_c3:
        if st.button("العودة للرئيسية", use_container_width=True):
            st.session_state["page"] = "welcome"
            st.rerun()

    st.divider()

    floor_names = proj["floors"]
    tab_labels = [f"{name}" for name in floor_names] + ["الملخص الإجمالي والتسعير"]
    tabs = st.tabs(tab_labels)

    for idx, fname in enumerate(floor_names):
        with tabs[idx]:
            render_floor_tab(idx, fname)

    with tabs[-1]:
        render_project_summary_tab(proj)

    inject_fixed_tabs_and_scroll()


# ---------------------------------------------------------
# توجيه الصفحات
# ---------------------------------------------------------
if st.session_state["page"] == "welcome" or not st.session_state.get("project"):
    render_welcome_page()
else:
    render_workspace_page()

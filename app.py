import math
import os
import tempfile
import ezdxf
import pandas as pd
import streamlit as st

try:
    from shapely.affinity import translate
    from shapely.geometry import LineString, MultiLineString, Polygon, MultiPolygon, GeometryCollection
    from shapely.ops import nearest_points, unary_union
except ImportError:
    st.error("مكتبة shapely غير مثبتة. يرجى تثبيتها بالأمر: pip install shapely")
    st.stop()

try:
    import plotly.graph_objects as go
    PLOTLY_AVAILABLE = True
except ImportError:
    PLOTLY_AVAILABLE = False

st.set_page_config(page_title="حصر الكميات الذكي (BOQ)", layout="wide")

# ---------------------------------------------------------
# تفعيل الاتجاه من اليمين إلى اليسار (RTL) وتنسيق الجداول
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
                padding-top: 1.1rem !important;
                padding-left: 0.75rem !important;
                padding-right: 0.75rem !important;
                padding-bottom: 2rem !important;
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


st.title("أداة حصر الكميات الذكي (BOQ) — التوليد التلقائي من السنترلاين")

mode = st.radio(
    "اختر طريقة إدخال المخطط / البيانات:",
    options=[
        "الخيار 1: قراءة ملف CAD (DXF) مجاناً (مُفعّل)",
        "الخيار 2: رفع جدول بيانات (CSV / Excel) — قيد التجهيز",
        "الخيار 3: قراءة مخطط (صورة / PDF) — قيد التجهيز",
    ],
    index=0,
)

st.divider()

# ---------------------------------------------------------
# معطيات الارتفاع والخصومات للجدار والمبنى الخارجي
# ---------------------------------------------------------
st.subheader("معطيات الارتفاع وسماكة الجدار")
h1, h2, h3, h4, h5, h6 = st.columns(6)
with h1:
    floor_to_floor_height = st.number_input(
        "الارتفاع الكلي (م)", min_value=0.5, value=3.20, step=0.05, format="%.2f"
    )
with h2:
    slab_top_deduction = st.number_input(
        "خصم البلاطة العلوي (م)", min_value=0.0, value=0.20, step=0.02, format="%.2f"
    )
with h3:
    bottom_finish_deduction = st.number_input(
        "خصم التشطيب السفلي (م)", min_value=0.0, value=0.10, step=0.02, format="%.2f"
    )
with h4:
    net_wall_height = max(0.0, floor_to_floor_height - slab_top_deduction - bottom_finish_deduction)
    st.metric("الارتفاع الصافي (م)", f"{net_wall_height:.2f} م")
with h5:
    ext_building_height = st.number_input(
        "الارتفاع الخارجي (م)", min_value=0.1, value=3.20, step=0.05, format="%.2f"
    )
with h6:
    wall_thickness = st.number_input(
        "سماكة الجدار / الطوب (م)", min_value=0.05, value=0.20, step=0.05, format="%.2f"
    )

st.subheader("معطيات الطوب / البلوك والهدر")
b1, b2, b3 = st.columns(3)
with b1:
    block_length = st.number_input("طول الطوبة / البلوكة (م)", min_value=0.05, value=0.40, step=0.05, format="%.2f")
with b2:
    block_height = st.number_input("ارتفاع الطوبة / البلوكة (م)", min_value=0.05, value=0.20, step=0.05, format="%.2f")
with b3:
    waste_percent = st.number_input("نسبة هدر الطوب (%)", min_value=0.0, value=10.0, step=1.0)

st.divider()

# ---------------------------------------------------------
# معطيات اللياسة الداخلية والخارجية + المواد (أسمنت ورمل)
# ---------------------------------------------------------
st.subheader("معطيات اللياسة الداخلية والخارجية (منفصلة)")
pl1, pl2, pl3, pl4 = st.columns(4)
with pl1:
    int_plaster_thickness = st.number_input(
        "سمك اللياسة الداخلية (م)", min_value=0.001, value=0.015, step=0.001, format="%.3f"
    )
with pl2:
    ext_plaster_thickness = st.number_input(
        "سمك اللياسة الخارجية (م)", min_value=0.001, value=0.020, step=0.001, format="%.3f"
    )
with pl3:
    sand_ratio = st.number_input(
        "نسبة الرمل في الخلطة (1 أسمنت : X رمل)", min_value=0.5, value=4.0, step=0.5, format="%.1f"
    )
with pl4:
    cement_unit = st.selectbox(
        "وحدة حساب الأسمنت:",
        options=["شوال (50 كجم)", "طن (1000 كجم)"],
        index=0,
    )

pl5, pl6, pl7 = st.columns(3)
with pl5:
    int_plaster_waste_pct = st.number_input("هدر لياسة داخلية (%)", min_value=0.0, value=10.0, step=1.0)
with pl6:
    ext_plaster_waste_pct = st.number_input("هدر لياسة خارجية (%)", min_value=0.0, value=10.0, step=1.0)
with pl7:
    dry_mortar_factor = st.number_input(
        "معامل تحويل المونة الجافة", min_value=1.0, value=1.25, step=0.05, format="%.2f",
        help="معامل هندسي لتعويض انكماش المونة عند الخلط بالماء (عادة 1.25 إلى 1.33، ضعه 1.00 لتجاهله)."
    )

# ---------------------------------------------------------
# معطيات الدهانات الداخلية والخارجية (منفصلة)
# ---------------------------------------------------------
st.subheader("معطيات الدهانات الداخلية والخارجية (منفصلة)")
pa1, pa2, pa3 = st.columns(3)
with pa1:
    int_paint_cov = st.number_input(
        "معدل فرد الدهان الداخلي (م² / لتر)", min_value=0.5, value=10.0, step=0.5, format="%.1f"
    )
with pa2:
    int_paint_coats = st.number_input("عدد أوجه الدهان الداخلي", min_value=1, value=2, step=1)
with pa3:
    int_paint_waste = st.number_input("نسبة هدر الدهان الداخلي (%)", min_value=0.0, value=5.0, step=1.0)

pa4, pa5, pa6 = st.columns(3)
with pa4:
    ext_paint_cov = st.number_input(
        "معدل فرد الدهان الخارجي (م² / لتر)", min_value=0.5, value=8.0, step=0.5, format="%.1f"
    )
with pa5:
    ext_paint_coats = st.number_input("عدد أوجه الدهان الخارجي", min_value=1, value=2, step=1)
with pa6:
    ext_paint_waste = st.number_input("نسبة هدر الدهان الخارجي (%)", min_value=0.0, value=10.0, step=1.0)

st.divider()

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

CEMENT_DENSITY_KG_PER_M3 = 1440.0
PX_PER_METER_AT_1_1 = 3779.527559  # 96 DPI: 1 inch = 2.54 cm = 96 px


def round_up_if_fraction(val: float) -> int:
    if val <= 0:
        return 0
    return int(math.ceil(val - 1e-12))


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


def generate_walls_from_centerline(
    layer_stats: dict, selected_layers: list[str], unit_scale: float, thickness_m: float
):
    lines = []
    for lname in selected_layers:
        info = layer_stats.get(lname, {})
        for seg in info.get("segments", []):
            scaled_pts = [(x * unit_scale, y * unit_scale) for x, y in seg]
            if len(scaled_pts) >= 2:
                lines.append(LineString(scaled_pts))

    if not lines:
        return 0.0, 0.0, 0.0, None, None

    merged_centerlines = unary_union(lines)
    centerline_len = round(float(merged_centerlines.length), 2)

    half_t = max(thickness_m / 2.0, 0.001)
    wall_geom = merged_centerlines.buffer(half_t, join_style=2, cap_style=2)

    ext_len = 0.0
    int_len = 0.0

    if isinstance(wall_geom, Polygon):
        ext_len = float(wall_geom.exterior.length)
        int_len = sum(float(interior.length) for interior in wall_geom.interiors)
    elif isinstance(wall_geom, MultiPolygon):
        for poly in wall_geom.geoms:
            ext_len += float(poly.exterior.length)
            int_len += sum(float(interior.length) for interior in poly.interiors)

    return centerline_len, round(int_len, 2), round(ext_len, 2), merged_centerlines, wall_geom


def build_opening_rectangles(
    layer_stats: dict,
    layers: list[str],
    unit_scale: float,
    thickness_m: float,
    merged_centerlines=None,
) -> list[Polygon]:
    """يحوّل خطوط الدايمنشن إلى مستطيلات بالعرض الفعلي للباب/الشباك وبسماكة الجدار، متمركزة على السنترلاين."""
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

            # ضبط طول الخط ليكون مساوياً تماماً لعرض الباب/الشباك المقاس
            ux, uy = dx / seg_len, dy / seg_len
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            half_w = exact_w / 2.0
            line = LineString([(mx - ux * half_w, my - uy * half_w), (mx + ux * half_w, my + uy * half_w)])

            # إسقاط منتصف الفتحة على أقرب نقطة في السنترلاين لتوسيط الهاتش
            if merged_centerlines is not None and not merged_centerlines.is_empty:
                mid = line.interpolate(0.5, normalized=True)
                _, snap_pt = nearest_points(mid, merged_centerlines)
                line = translate(line, xoff=snap_pt.x - mid.x, yoff=snap_pt.y - mid.y)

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
    wall_thickness_m: float = 0.20,
    scale_denom: int | None = None,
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
        fig.add_trace(
            go.Scatter(
                x=ext_x,
                y=ext_y,
                mode="lines",
                name="الجدار الخارجي (أحمر)",
                line=dict(color="#E63946", width=3),
            )
        )

    if int_x:
        fig.add_trace(
            go.Scatter(
                x=int_x,
                y=int_y,
                mode="lines",
                name="الجدار الداخلي (بنفسجي)",
                line=dict(color="#6D28D9", width=3),
            )
        )

    if cl_x:
        fig.add_trace(
            go.Scatter(
                x=cl_x,
                y=cl_y,
                mode="lines",
                name="السنترلاين / الطوب (أخضر متقطع)",
                line=dict(color="#2A9D8F", width=2, dash="dash"),
            )
        )

    hatch_spacing = max(wall_thickness_m * 0.40, 0.06)

    if door_rects:
        dx, dy = extract_hatch_xy(door_rects, spacing=hatch_spacing)
        fig.add_trace(
            go.Scatter(
                x=dx,
                y=dy,
                mode="lines",
                name="الأبواب المخصومة (تهشير أسود 45°)",
                line=dict(color="#000000", width=2),
            )
        )

    if window_rects:
        wx, wy = extract_hatch_xy(window_rects, spacing=hatch_spacing)
        fig.add_trace(
            go.Scatter(
                x=wx,
                y=wy,
                mode="lines",
                name="الشبابيك المخصومة (تهشير أزرق 45°)",
                line=dict(color="#0066FF", width=2),
            )
        )

    scale_title = f"مقياس الرسم 1:{scale_denom}" if scale_denom else "مقياس تلقائي"
    layout_kwargs = dict(
        title=f"معاينة المخطط ({scale_title}) — الجدران المولّدة ومواقع الأبواب والشبابيك",
        xaxis_title="المحور X (م)",
        yaxis_title="المحور Y (م)",
        yaxis=dict(scaleanchor="x", scaleratio=1, dtick=0.5 if (scale_denom and scale_denom <= 25) else 1.0),
        xaxis=dict(dtick=0.5 if (scale_denom and scale_denom <= 25) else 1.0),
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

        # ضمان حدود معقولة للعرض والارتفاع مع الحفاظ على التناسب
        fig_w = max(460, min(plot_w + 285, 2200))
        fig_h = max(360, min(plot_h + 115, 1800))

        layout_kwargs["width"] = fig_w
        layout_kwargs["height"] = fig_h
        layout_kwargs["xaxis"]["range"] = [minx - pad_m, maxx + pad_m]
        layout_kwargs["yaxis"]["range"] = [miny - pad_m, maxy + pad_m]
    else:
        layout_kwargs["height"] = 540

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


def build_materials_summary_table(result_df: pd.DataFrame, cement_unit_choice: str) -> pd.DataFrame:
    unit_tag = "شوال" if cement_unit_choice.startswith("شوال") else "طن"

    total_bricks = float(result_df["عدد الطوب النهائي (مع الهدر)"].sum())
    total_cement = float(
        result_df[f"أسمنت لياسة داخلية ({unit_tag})"].sum()
        + result_df[f"أسمنت لياسة خارجية ({unit_tag})"].sum()
    )
    total_sand = float(
        result_df["رمل لياسة داخلية (م³)"].sum()
        + result_df["رمل لياسة خارجية (م³)"].sum()
    )
    total_int_paint = float(result_df["دهان داخلي (لتر)"].sum())
    total_ext_paint = float(result_df["دهان خارجي (لتر)"].sum())

    rows = [
        {"البند": "الطوب", "العدد": round(total_bricks, 2), "الوحدة": "بلوك / طوبة"},
        {"البند": "الأسمنت", "العدد": round(total_cement, 2), "الوحدة": unit_tag},
        {"البند": "الرمل", "العدد": round(total_sand, 3), "الوحدة": "م³"},
        {"البند": "الدهان الداخلي", "العدد": round(total_int_paint, 2), "الوحدة": "لتر"},
        {"البند": "الدهان الخارجي", "العدد": round(total_ext_paint, 2), "الوحدة": "لتر"},
    ]
    return pd.DataFrame(rows)


if mode.startswith("الخيار 1"):
    st.subheader("الخيار 1: قراءة ملف CAD (DXF) وتوليد الجدران تلقائياً")
    uploaded_dxf = st.file_uploader("ارفع ملف DXF")

    if uploaded_dxf is not None:
        if not uploaded_dxf.name.lower().endswith(".dxf"):
            st.error("يرجى اختيار ملف بامتداد .dxf فقط.")
            st.stop()

        try:
            parsed = parse_dxf_bytes(uploaded_dxf.getvalue())
            unit_code = parsed["unit_code"]
            detected_unit_label = parsed["unit_label"]
            detected_scale = parsed["unit_scale"]
            layer_stats = parsed["layer_stats"]

            u_col1, u_col2, u_col3 = st.columns(3)
            u_col1.metric("وحدة القياس في الملف ($INSUNITS)", detected_unit_label)
            u_col2.metric("معامل التحويل إلى متر", f"{detected_scale:g}")
            u_col3.metric("رمز الوحدة الرقمي", str(unit_code))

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
                "تأكيد أو تغيير وحدة القياس المعتمدة للحساب:",
                options=unit_options,
                format_func=lambda x: x[0],
                index=default_idx,
            )
            unit_scale = unit_choice[1]

            all_layers = sorted(layer_stats.keys())

            st.divider()
            st.subheader("1. اختيار طبقة السنترلاين للجدران")

            brick_cl_layers = st.multiselect(
                "طبقة السنترلاين للجدران (Wall Centerline Layer):",
                options=all_layers,
                default=[],
                key="brick_cl_layers_sel",
            )

            cl_len_m, auto_int_len_m, auto_ext_len_m, merged_cl_geom, wall_geom = generate_walls_from_centerline(
                layer_stats, brick_cl_layers, unit_scale, wall_thickness
            )

            if brick_cl_layers and cl_len_m > 0:
                g1, g2, g3 = st.columns(3)
                g1.metric("طول السنترلاين (للطوب)", f"{cl_len_m:.2f} م")
                g2.metric("طول الجدار الداخلي (مولّد تلقائياً)", f"{auto_int_len_m:.2f} م")
                g3.metric("طول الجدار الخارجي (مولّد تلقائياً)", f"{auto_ext_len_m:.2f} م")

            # ---------------------------------------------------------
            # 2. خصم الفتحات (متعدد الأنواع للأبواب والشبابيك)
            # ---------------------------------------------------------
            st.divider()
            st.subheader("2. خصم الفتحات (الأبواب والشبابيك) — متعدد الأنواع")

            cnt_col1, cnt_col2 = st.columns(2)
            with cnt_col1:
                num_door_types = st.number_input(
                    "عدد أنواع الأبواب:",
                    min_value=1,
                    max_value=20,
                    value=1,
                    step=1,
                    key="num_door_types_inp",
                )
            with cnt_col2:
                num_window_types = st.number_input(
                    "عدد أنواع الشبابيك:",
                    min_value=1,
                    max_value=20,
                    value=1,
                    step=1,
                    key="num_window_types_inp",
                )

            # --- أنواع الأبواب ---
            st.markdown("**أ) أنواع الأبواب:**")
            all_door_layers = []
            total_ext_doors_m2 = 0.0
            total_int_doors_m2 = 0.0

            for i in range(int(num_door_types)):
                d_c1, d_c2, d_c3, d_c4 = st.columns([2.2, 1.3, 1.0, 1.0])
                with d_c1:
                    d_layers = st.multiselect(
                        f"طبقة دايمنشن الباب (نوع {i + 1}):",
                        options=all_layers,
                        default=[],
                        key=f"door_dim_layers_{i}",
                    )
                with d_c2:
                    d_loc = st.selectbox(
                        f"موقع الباب (نوع {i + 1}):",
                        options=["خارجي", "داخلي (بين الغرف)"],
                        index=0,
                        key=f"door_loc_{i}",
                        help="الخارجي يُخصم من الطوب والداخلي والخارجي. الداخلي يُخصم من الطوب ووجهي الجدار الداخلي.",
                    )
                with d_c3:
                    d_h = st.number_input(
                        f"ارتفاع الباب {i + 1} (م)",
                        min_value=0.05,
                        value=2.10,
                        step=0.05,
                        format="%.2f",
                        key=f"door_h_{i}",
                    )
                d_w_m, d_ded_m2, d_cnt = calc_opening_from_dim_layers(
                    layer_stats, d_layers, unit_scale, d_h
                )
                with d_c4:
                    st.metric(
                        f"خصم باب {i + 1}",
                        f"{d_ded_m2:.2f} م²",
                        help=f"عدد الدايمنشن: {d_cnt} | مجموع العرض: {d_w_m:.2f} م × ارتفاع {d_h:.2f} م",
                    )

                all_door_layers.extend(d_layers)
                if d_loc == "خارجي":
                    total_ext_doors_m2 += d_ded_m2
                else:
                    total_int_doors_m2 += d_ded_m2

            # --- أنواع الشبابيك ---
            st.markdown("**ب) أنواع الشبابيك:**")
            all_window_layers = []
            total_windows_m2 = 0.0

            for j in range(int(num_window_types)):
                w_c1, w_c2, w_c3 = st.columns([3.0, 1.0, 1.0])
                with w_c1:
                    w_layers = st.multiselect(
                        f"طبقة دايمنشن الشباك (نوع {j + 1}):",
                        options=all_layers,
                        default=[],
                        key=f"window_dim_layers_{j}",
                    )
                with w_c2:
                    w_h = st.number_input(
                        f"ارتفاع الشباك {j + 1} (م)",
                        min_value=0.05,
                        value=1.20,
                        step=0.05,
                        format="%.2f",
                        key=f"window_h_{j}",
                    )
                w_w_m, w_ded_m2, w_cnt = calc_opening_from_dim_layers(
                    layer_stats, w_layers, unit_scale, w_h
                )
                with w_c3:
                    st.metric(
                        f"خصم شباك {j + 1}",
                        f"{w_ded_m2:.2f} م²",
                        help=f"عدد الدايمنشن: {w_cnt} | مجموع العرض: {w_w_m:.2f} م × ارتفاع {w_h:.2f} م",
                    )

                all_window_layers.extend(w_layers)
                total_windows_m2 += w_ded_m2

            unique_door_layers = list(dict.fromkeys(all_door_layers))
            unique_window_layers = list(dict.fromkeys(all_window_layers))

            # ---------------------------------------------------------
            # المعاينة البصرية للمخطط بمقياس رسم محدد + تهشير بالعرض الفعلي
            # ---------------------------------------------------------
            if brick_cl_layers and cl_len_m > 0 and wall_geom is not None:
                st.divider()
                st.subheader("المعاينة البصرية للمخطط (الجدران المولّدة والفتحات المخصومة)")

                scale_options = {
                    "تلقائي (ملائم للشاشة)": None,
                    "1:20 (تفصيلي)": 20,
                    "1:25": 25,
                    "1:50 (معماري قياسي)": 50,
                    "1:100": 100,
                    "1:200": 200,
                }
                sc_col1, _ = st.columns([1.2, 2.8])
                with sc_col1:
                    selected_scale_label = st.selectbox(
                        "مقياس الرسم المعتمد للعرض:",
                        options=list(scale_options.keys()),
                        index=3,
                        key="drawing_scale_sel",
                    )
                selected_scale_denom = scale_options[selected_scale_label]

                if PLOTLY_AVAILABLE:
                    door_rects = build_opening_rectangles(
                        layer_stats,
                        unique_door_layers,
                        unit_scale,
                        wall_thickness,
                        merged_centerlines=merged_cl_geom,
                    )
                    window_rects = build_opening_rectangles(
                        layer_stats,
                        unique_window_layers,
                        unit_scale,
                        wall_thickness,
                        merged_centerlines=merged_cl_geom,
                    )
                    fig = build_walls_preview_figure(
                        merged_cl_geom,
                        wall_geom,
                        door_rects=door_rects,
                        window_rects=window_rects,
                        wall_thickness_m=wall_thickness,
                        scale_denom=selected_scale_denom,
                    )
                    st.plotly_chart(fig, use_container_width=(selected_scale_denom is None))
                else:
                    st.warning("لعرض المعاينة البصرية، يرجى تثبيت مكتبة plotly بالأمر: pip install plotly")

            ext_openings_m2 = round(total_ext_doors_m2 + total_windows_m2, 2)
            bricks_deduction_m2 = round(ext_openings_m2 + total_int_doors_m2, 2)
            internal_deduction_m2 = round(ext_openings_m2 + (total_int_doors_m2 * 2.0), 2)
            external_deduction_m2 = ext_openings_m2

            summary_rows = []
            for lname, info in sorted(layer_stats.items()):
                len_m = round(info["length_raw"] * unit_scale, 2)
                dim_m = round(info["dim_sum_raw"] * unit_scale, 2)
                if info["count"] > 0 or info["dim_count"] > 0 or info["types"]:
                    summary_rows.append(
                        {
                            "الطبقة (Layer)": lname,
                            "عناصر الخطوط": info["count"],
                            "طول الخطوط (م)": len_m,
                            "عدد الدايمنشن": info["dim_count"],
                            "مجموع الدايمنشن (م)": dim_m,
                            "أنواع الكائنات": ", ".join(info["types"]) or "—",
                        }
                    )

            with st.expander("فحص جميع الطبقات والكائنات الموجودة داخل ملف DXF"):
                if summary_rows:
                    render_rtl_table(pd.DataFrame(summary_rows))
                else:
                    st.warning("لم يتم العثور على عناصر في modelspace.")

            if brick_cl_layers and cl_len_m > 0:
                dxf_rows = [
                    {
                        "خصم الفتحات (م²)": bricks_deduction_m2,
                        "الطول (م)": cl_len_m,
                        "النوع": "طوب (سنتر لاين)",
                        "البند": "الطوب (سنتر لاين)",
                    },
                    {
                        "خصم الفتحات (م²)": internal_deduction_m2,
                        "الطول (م)": auto_int_len_m,
                        "النوع": "جدار داخلي",
                        "البند": "الجدار الداخلي (مولّد تلقائياً)",
                    },
                    {
                        "خصم الفتحات (م²)": external_deduction_m2,
                        "الطول (م)": auto_ext_len_m,
                        "النوع": "جدار خارجي",
                        "البند": "الجدار الخارجي (مولّد تلقائياً)",
                    },
                ]

                st.subheader("3. جدول المعطيات (يمكنك تعديل أي رقم يدوياً — البند على اليمين)")
                edited_dxf_df = st.data_editor(
                    pd.DataFrame(dxf_rows),
                    num_rows="dynamic",
                    use_container_width=True,
                    hide_index=True,
                    key="editor_opt1",
                )

                result_df = calculate_boq(
                    edited_dxf_df,
                    net_wall_height,
                    ext_building_height,
                    block_length,
                    block_height,
                    waste_percent,
                    int_plaster_thickness,
                    ext_plaster_thickness,
                    sand_ratio,
                    cement_unit,
                    int_plaster_waste_pct,
                    ext_plaster_waste_pct,
                    dry_mortar_factor,
                    int_paint_cov,
                    int_paint_coats,
                    int_paint_waste,
                    ext_paint_cov,
                    ext_paint_coats,
                    ext_paint_waste,
                )

                unit_tag = "شوال" if cement_unit.startswith("شوال") else "طن"

                stages_df = result_df[
                    [
                        "البند",
                        "النوع",
                        "الطول (م)",
                        "الارتفاع المعتمد (م)",
                        "المساحة قبل حذف الفتحات (م²)",
                        "خصم الفتحات (م²)",
                        "المساحة النهائية بعد حذف الفتحات (م²)",
                        "عدد الطوب (بدون هدر)",
                        "عدد الطوب النهائي (مع الهدر)",
                        "لياسة داخلية (م²)",
                        f"أسمنت لياسة داخلية ({unit_tag})",
                        "رمل لياسة داخلية (م³)",
                        "لياسة خارجية (م²)",
                        f"أسمنت لياسة خارجية ({unit_tag})",
                        "رمل لياسة خارجية (م³)",
                        "مساحة دهان داخلي (م²)",
                        "دهان داخلي (لتر)",
                        "مساحة دهان خارجي (م²)",
                        "دهان خارجي (لتر)",
                    ]
                ]

                st.markdown("**جدول الحساب التفصيلي (من اليمين لليسار):**")
                render_rtl_table(stages_df)

                m1, m2, m3, m4 = st.columns(4)
                m1.metric("إجمالي الطوب النهائي (مع الهدر)", f"{float(result_df['عدد الطوب النهائي (مع الهدر)'].sum()):,.2f}")
                m2.metric("لياسة داخلية (م²) / خارجية (م²)", f"{float(result_df['لياسة داخلية (م²)'].sum()):,.2f} | {float(result_df['لياسة خارجية (م²)'].sum()):,.2f}")
                m3.metric("دهان داخلي (لتر)", f"{float(result_df['دهان داخلي (لتر)'].sum()):,.2f}")
                m4.metric("دهان خارجي (لتر)", f"{float(result_df['دهان خارجي (لتر)'].sum()):,.2f}")

                st.download_button(
                    label="تحميل جدول الكميات النهائي (CSV)",
                    data=stages_df.to_csv(index=False).encode("utf-8-sig"),
                    file_name="boq_bricks_plaster_paint.csv",
                    mime="text/csv",
                )

                # ---------------------------------------------------------
                # 4. التقريب لأعلى بعد جدول الحساب الأخير
                # ---------------------------------------------------------
                st.divider()
                st.subheader("4. التقريب لأعلى بعد جدول الحساب الأخير")
                enable_post_rounding = st.checkbox(
                    "تفعيل التقريب لأعلى لجدول الحساب (أي كسر بعد الفاصلة يُقرّب للأعلى، مثال: 1.1 ← 2)",
                    value=False,
                    key="post_rounding_checkbox",
                )

                if enable_post_rounding:
                    rounded_df = build_rounded_table(stages_df)
                    render_rtl_table(rounded_df)

                    r1, r2, r3, r4 = st.columns(4)
                    r1.metric("الطوب المقرب (مع الهدر)", f"{int(rounded_df['عدد الطوب النهائي (مع الهدر) [مقرب لأعلى]'].sum()):,}")
                    r2.metric("لياسة داخلية مقربة (م²)", f"{int(rounded_df['لياسة داخلية (م²) [مقرب لأعلى]'].sum()):,}")
                    r3.metric("لياسة خارجية مقربة (م²)", f"{int(rounded_df['لياسة خارجية (م²) [مقرب لأعلى]'].sum()):,}")
                    r4.metric("دهان داخلي / خارجي (لتر)", f"{int(rounded_df['دهان داخلي (لتر) [مقرب لأعلى]'].sum()):,} | {int(rounded_df['دهان خارجي (لتر) [مقرب لأعلى]'].sum()):,}")

                    st.download_button(
                        label="تحميل الجدول بعد التقريب (CSV)",
                        data=rounded_df.to_csv(index=False).encode("utf-8-sig"),
                        file_name="boq_rounded_final.csv",
                        mime="text/csv",
                    )

                # ---------------------------------------------------------
                # 5. جدول المواد النهائي وخيار التقريب الخاص به
                # ---------------------------------------------------------
                st.divider()
                st.subheader("5. جدول المواد النهائي (البند | العدد | الوحدة)")
                materials_df = build_materials_summary_table(result_df, cement_unit)
                render_rtl_table(materials_df)

                enable_materials_rounding = st.checkbox(
                    "تفعيل التقريب لأعلى لجدول المواد (أي كسر عشري يُقرّب إلى العدد الصحيح الأعلى)",
                    value=False,
                    key="materials_rounding_checkbox",
                )

                if enable_materials_rounding:
                    materials_rounded_df = materials_df.copy()
                    materials_rounded_df["العدد [مقرب لأعلى]"] = (
                        pd.to_numeric(materials_rounded_df["العدد"], errors="coerce")
                        .fillna(0.0)
                        .apply(round_up_if_fraction)
                        .astype(int)
                    )
                    render_rtl_table(materials_rounded_df)
                    st.download_button(
                        label="تحميل جدول المواد بعد التقريب (CSV)",
                        data=materials_rounded_df.to_csv(index=False).encode("utf-8-sig"),
                        file_name="boq_materials_rounded.csv",
                        mime="text/csv",
                    )
                    pricing_base_qty = materials_rounded_df["العدد [مقرب لأعلى]"].astype(float)
                else:
                    st.download_button(
                        label="تحميل جدول المواد (CSV)",
                        data=materials_df.to_csv(index=False).encode("utf-8-sig"),
                        file_name="boq_materials.csv",
                        mime="text/csv",
                    )
                    pricing_base_qty = pd.to_numeric(materials_df["العدد"], errors="coerce").fillna(0.0)

                # ---------------------------------------------------------
                # 6. جدول تسعير المواد والتكلفة الإجمالية
                # ---------------------------------------------------------
                st.divider()
                st.subheader("6. جدول تسعير المواد والتكلفة الإجمالية")

                curr_col1, _ = st.columns([1, 3])
                with curr_col1:
                    currency_label = st.text_input("العملة المعتمدة:", value="ر.س", key="currency_input")

                st.markdown("**أدخل سعر الوحدة الواحدة لكل مادة (حسب الوحدة المختارة):**")
                price_editor_df = pd.DataFrame(
                    {
                        f"سعر الوحدة ({currency_label})": [0.0] * len(materials_df),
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
                            f"سعر الوحدة ({currency_label})",
                            min_value=0.0,
                            step=0.5,
                            format="%.2f",
                        )
                    },
                    key="materials_pricing_editor",
                )

                unit_prices = pd.to_numeric(
                    edited_prices_df[f"سعر الوحدة ({currency_label})"], errors="coerce"
                ).fillna(0.0)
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
                            "البند": "المجموع النهائي",
                            "العدد": None,
                            "الوحدة": "—",
                            f"سعر الوحدة ({currency_label})": None,
                            f"الإجمالي ({currency_label})": grand_total,
                        }
                    ]
                )
                final_pricing_with_total = pd.concat([final_pricing_df, total_row_df], ignore_index=True)

                st.markdown("**جدول التسعير النهائي:**")
                render_rtl_table(final_pricing_with_total, highlight_last_row=True)

                st.metric(f"إجمالي تكلفة المواد ({currency_label})", f"{grand_total:,.2f} {currency_label}")

                st.download_button(
                    label="تحميل جدول التسعير النهائي (CSV)",
                    data=final_pricing_with_total.to_csv(index=False).encode("utf-8-sig"),
                    file_name="boq_materials_pricing.csv",
                    mime="text/csv",
                )
            else:
                st.warning("اختر طبقة السنترلاين للجدران لبدء التوليد والحساب التلقائي.")
        except Exception as e:
            st.error(f"تعذر قراءة ملف DXF: {e}")
    else:
        st.info("ارفع ملف `.dxf` لبدء الحصر الهندسي المجاني.")

elif mode.startswith("الخيار 2"):
    st.info("الخيار 2 (CSV / Excel) قيد التجهيز.")

elif mode.startswith("الخيار 3"):
    st.info("الخيار 3 (صورة / PDF) قيد التجهيز.")

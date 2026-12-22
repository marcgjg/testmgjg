"""Shared Plotly styling for the GOMBA teaching apps.

Drop this file into the root of each app repo (alongside the main .py file),
then add two lines to the app, immediately after its imports:

    from gomba_theme import apply_theme
    apply_theme()

Every figure created afterwards picks up the palette, fonts, gridlines and
backgrounds automatically - no changes to individual go.Figure() calls.

NOTE: anything an app sets explicitly in fig.update_layout() still wins over
the template. To get the full effect, remove per-app overrides of font size,
plot_bgcolor, paper_bgcolor and gridcolor once this is in place. Keep the
things that genuinely differ per chart: titles, axis titles, height, dtick,
axis ranges, hovermode and legend position.
"""

import plotly.graph_objects as go
import plotly.io as pio

# Palette anchored on the navy already used for headings, extended with the
# Tailwind-family colours already present in the newer apps' buttons and
# markers, so charts across the suite read as one set.
COLORWAY = [
    "#1E3A8A",  # navy   - primary series
    "#DC2626",  # red    - contrast series (tax shield, warnings)
    "#059669",  # green  - Stock A / positive
    "#F97316",  # orange - Stock B
    "#7C3AED",  # violet
    "#0891B2",  # cyan
    "#CA8A04",  # amber
    "#DB2777",  # pink
    "#65A30D",  # lime
    "#64748B",  # slate  - reference lines, de-emphasised series
]

GRID = "rgba(226, 232, 240, 0.9)"   # slate-200
INK = "#1E293B"                     # slate-800, matches config.toml textColor
NAVY = "#1E3A8A"

TEMPLATE_NAME = "gomba"


def _build_template() -> go.layout.Template:
    axis = dict(
        gridcolor=GRID,
        zerolinecolor=GRID,
        linecolor=GRID,
        title=dict(font=dict(size=15, color=INK)),
        tickfont=dict(size=13, color=INK),
    )
    return go.layout.Template(
        layout=dict(
            colorway=COLORWAY,
            font=dict(family="Arial, Helvetica, sans-serif", size=14, color=INK),
            title=dict(font=dict(size=20, color=NAVY), x=0.5, xanchor="center"),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(248, 250, 252, 0.5)",
            xaxis=axis,
            yaxis=axis,
            margin=dict(l=70, r=40, t=70, b=60),
            legend=dict(
                font=dict(size=13),
                bgcolor="rgba(255,255,255,0.75)",
                bordercolor="rgba(0,0,0,0.12)",
                borderwidth=1,
            ),
            colorscale=dict(sequential=[[0, "#EFF6FF"], [1, NAVY]]),
        )
    )


def apply_theme(set_default: bool = True) -> str:
    """Register the shared template and (by default) make it the default."""
    pio.templates[TEMPLATE_NAME] = _build_template()
    if set_default:
        # Layered on Plotly's own light theme so unset properties still
        # get sensible defaults.
        pio.templates.default = f"plotly_white+{TEMPLATE_NAME}"
    return TEMPLATE_NAME


def svg_download_button(fig, filename="chart", key=None,
                        width=1200, height=620,
                        label="⬇️ Download as SVG"):
    """Render a single "Download as SVG" button underneath a Plotly figure.

    Plotly's own toolbar camera always rasterises to PNG regardless of the
    format setting, so this calls Plotly.toImage directly to produce a true
    vector file (good for slides).

    Usage, immediately after st.plotly_chart(...):

        svg_download_button(fig, filename="npv_profile", key="npv")

    `key` must be unique if a page shows more than one button.
    """
    import uuid as _uuid
    import streamlit as st

    btn_id = "btn-svg-" + (key or _uuid.uuid4().hex[:8])
    fig_json = fig.to_json()
    html = f"""
    <style>html, body {{ overflow: hidden; }}</style>
    <div style="margin: 6px 0 4px 0;">
        <button id="{btn_id}" style="
            background-color: #2563EB; color: white; border: none;
            padding: 8px 18px; border-radius: 6px; cursor: pointer;
            font-size: 13px; font-weight: 500;
        ">{label}</button>
    </div>
    <script src="https://cdn.plot.ly/plotly-2.35.0.min.js"></script>
    <script>
    (function() {{
        var figData = {fig_json};
        document.getElementById('{btn_id}').addEventListener('click', function() {{
            Plotly.toImage(figData, {{format: 'svg', width: {width}, height: {height}}})
                .then(function(dataUrl) {{
                    var a = document.createElement('a');
                    a.href = dataUrl;
                    a.download = '{filename}.svg';
                    a.click();
                }});
        }});
    }})();
    </script>
    """
    # st.components.v1.html is deprecated; st.iframe (Streamlit >= 1.56)
    # embeds the same HTML string. NB: the HTML must not start with "/",
    # or st.iframe treats it as a URL - the leading newline above avoids that.
    if hasattr(st, "iframe"):
        st.iframe(html, height=60)
    else:  # older Streamlit versions
        st.components.v1.html(html, height=60)

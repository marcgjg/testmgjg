import streamlit as st
import numpy as np
import numpy_financial as npf
import plotly.graph_objects as go
import re

from gomba_theme import apply_theme, svg_download_button
apply_theme()


def parse_locale_float(raw):
    """Parse text as a float, accepting either '.' or ',' as the decimal
    separator (European-locale students often type a decimal comma, which
    plain float() rejects outright). Returns None if unparseable."""
    if raw is None:
        return None
    if isinstance(raw, (int, float, np.integer, np.floating)):
        return float(raw)
    s = str(raw).strip().replace(" ", "").replace("\u00a0", "")
    if s == "":
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None

# Set the page layout to wide and add a custom title/icon
st.set_page_config(
    page_title="NPV/IRR Calculator",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Colours shared by the CSS and the chart, matching the gomba_theme palette.
NAVY = "#1E3A8A"
GREEN = "#059669"
RED = "#DC2626"
SLATE = "#64748B"
BORDER = "#E2E8F0"
CARD_BG = "#F8FAFC"
IRR_COLORS = [RED, "#7C3AED", "#F97316", GREEN]

# Custom CSS for better styling.
# Note: cards are real Streamlit containers (st.container(border=True)) rather
# than hand-written <div> wrappers, because divs opened and closed in separate
# st.markdown calls never survive Streamlit's sanitiser. The CSS below styles
# those containers directly.
st.markdown(f"""
<style>
    .main-header {{
        font-size: 2.5rem;
        font-weight: 700;
        color: {NAVY};
        margin-bottom: 1rem;
        text-align: center;
    }}
    /* Real bordered cards (st.container(border=True)) */
    [data-testid="stVerticalBlockBorderWrapper"] {{
        background-color: {CARD_BG};
        border: 1px solid {BORDER};
        border-radius: 10px;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.06);
    }}
    .subheader {{
        font-size: 1.5rem;
        font-weight: 600;
        color: {NAVY};
        margin-bottom: 0.5rem;
    }}
    .footer {{
        text-align: center;
        margin-top: 2rem;
        padding-top: 1rem;
        border-top: 1px solid {BORDER};
        font-size: 0.8rem;
        color: {SLATE};
    }}
    .stSlider label {{
        font-weight: 500;
        color: #334155;
    }}
    /* Cash flow summary table (a single st.markdown call, so it renders) */
    .cf-table table {{
        border-collapse: collapse;
        width: 100%;
    }}
    .cf-table th {{
        text-align: center;
        background-color: #EFF6FF;
        color: {NAVY};
        padding: 0.4rem;
        border-bottom: 2px solid {BORDER};
    }}
    .cf-table td {{
        padding: 0.35rem 0.4rem;
        border-bottom: 1px solid {BORDER};
    }}
    .cf-table tbody tr:nth-child(even) {{
        background-color: {CARD_BG};
    }}
    /* Body text inside cards/boxes and on widget labels: Streamlit's
       defaults are noticeably smaller than the headings above. */
    .stMarkdown p, .stMarkdown li,
    .block-container p, .block-container li,
    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li {{
        font-size: 17px;
    }}
    label, label p,
    [data-testid="stWidgetLabel"] p {{
        font-size: 16px !important;
    }}
    /* Slider value/min/max labels sit in a fixed-height strip above the
       track, so they must NOT scale with the body text or they collide
       with the handles. Confirmed via DevTools: stSliderTickBar sits at
       top:100% with margin-top:-0.75rem, deliberately overlapping the track.
       That negative margin - not font-size - is what pulls the numbers onto
       the dots. Override the margin to push it back down instead. */
    .stSlider [data-testid="stSliderTickBar"] {{
        margin-top: 0.5rem !important;
    }}
    .stSlider {{
        padding-bottom: 1rem;
    }}
</style>
""", unsafe_allow_html=True)

# Custom header with logo/title
st.markdown(
    f'<h1 style="text-align:center; color:{NAVY};">📊 NPV and IRR Visualizer</h1>',
    unsafe_allow_html=True,
)

# Add a description
with st.expander("ℹ️ About this tool", expanded=False):
    st.markdown("""
    This tool helps you visualize the **Net Present Value (NPV)** and **Internal Rate of Return (IRR)** for a series of cash flows.

    - **NPV (Net Present Value)**: Calculates the present value of future cash flows minus the initial investment
    - **IRR (Internal Rate of Return)**: The discount rate at which the NPV equals zero

    Enter your cash flows as comma-separated values, with the initial investment as a negative number.
    """)

# The text area is tied to st.session_state["cf_input"] via its key, so its
# contents survive reruns (e.g. moving the slider). The template button
# writes the example straight into that state.
TEMPLATE_CASH_FLOWS = "-1000\n300\n400\n500\n600"
if "cf_input" not in st.session_state:
    st.session_state.cf_input = ""

def set_template():
    st.session_state.cf_input = TEMPLATE_CASH_FLOWS

# Create two columns: left for controls; right for diagram
col_left, col_right = st.columns([1, 2])

with col_left:
    # Card for input controls
    with st.container(border=True):
        st.markdown('<div class="subheader">Cash Flow Inputs</div>', unsafe_allow_html=True)

        # Let students enter cash flows one per line (or semicolon-separated).
        # Commas used to double as BOTH the value separator and, for
        # European-locale students, the decimal separator (e.g. "300,5" meant
        # as one value got split into "300" and "5"). Newlines/semicolons free
        # up the comma so each value can use either "." or "," for decimals.
        cash_flow_input = st.text_area(
            "Enter cash flows for each period (one per line, or separated by semicolons):",
            key="cf_input",
            # Tall enough to show every line of the example template (6 lines)
            # without scrolling; students can still drag the corner to resize.
            height=190,
            help=("Enter the initial investment as a negative number, then each cash inflow "
                  "on its own line (or separated with semicolons). Decimals can use a comma "
                  "or a point, e.g. 300,5 or 300.5. A single comma-separated line is also "
                  "still accepted, but then each value must use a point for its decimals, "
                  "since commas are acting as the separator between values there.")
        )

        # Convert the cash flow input into a list of floats. Prefer newline/
        # semicolon separators (each token parsed with parse_locale_float, which
        # tolerates a decimal comma); fall back to legacy comma-separated parsing
        # only when no newline or semicolon is present.
        raw = cash_flow_input.strip()
        if raw == "":
            # Nothing entered yet (the normal state on first load): show a neutral
            # prompt rather than an error.
            st.info("Enter your cash flows above, or click **Use Example Template** to load an example.", icon="✏️")
            valid_input = False
        else:
            if ";" in raw or "\n" in raw:
                tokens = [t for t in re.split(r"[;\n]+", raw) if t.strip() != ""]
            else:
                tokens = [t for t in raw.split(",") if t.strip() != ""]
            cash_flows = [parse_locale_float(t) for t in tokens]
            valid_input = bool(tokens) and all(v is not None for v in cash_flows)
            if not valid_input:
                st.error("Please enter one valid number per line (or separated by semicolons).", icon="⚠️")

        # Option to add a template - using the callback function
        if st.button("📋 Use Example Template", on_click=set_template):
            pass  # The callback function will handle setting the template flag

    if valid_input:
        # Card for displaying cash flow table
        with st.container(border=True):
            st.markdown('<div class="subheader">Cash Flow Summary</div>', unsafe_allow_html=True)

            # Create a table showing periods and cash flows
            periods = list(range(len(cash_flows)))

            # Display cash flow table with custom styling. The whole table is
            # written in a single st.markdown call, so it survives sanitising.
            cf_table = "<div class='cf-table'><table width='100%'><thead><tr><th>Period</th><th>Cash Flow</th></tr></thead><tbody>"

            for i, cf in zip(periods, cash_flows):
                # Highlight negative values in red, positive in green
                color = RED if cf < 0 else GREEN if cf > 0 else "#000000"
                cf_table += f"<tr><td style='text-align: center;'>{i}</td><td style='text-align: right; color: {color};'>€{cf:,.2f}</td></tr>"

            cf_table += "</tbody></table></div>"
            st.markdown(cf_table, unsafe_allow_html=True)

            # Calculate and display initial investment and total cash inflows
            init_investment = cash_flows[0] if cash_flows[0] < 0 else 0
            total_inflows = sum(cf for cf in cash_flows if cf > 0)

            col1, col2 = st.columns(2)
            with col1:
                # abs() so the investment reads as an amount, not a negative
                st.metric("Initial Investment", f"€{abs(init_investment):,.2f}")
            with col2:
                st.metric("Total Cash Inflows", f"€{total_inflows:,.2f}")

    # Card for discount rate controls
    with st.container(border=True):
        st.markdown('<div class="subheader">Discount Rate Settings</div>', unsafe_allow_html=True)

        # Slider to select a discount rate range (in percentages)
        discount_rate_range = st.slider(
            "Discount Rate Range (%):",
            min_value=0,
            max_value=50,
            value=(0, 30),
            help="Select the range of discount rates to analyze"
        )
        min_rate, max_rate = discount_rate_range
        min_rate_dec = min_rate / 100.0
        max_rate_dec = max_rate / 100.0

        # Simplified resolution control - using High as default
        resolution = st.radio(
            "Chart Detail Level:",
            options=["Standard", "High"],
            index=1,  # Default to High
            horizontal=True,
            help="High detail provides a smoother curve and better exports"
        )

        # Set number of points based on resolution choice
        num_points = 500 if resolution == "High" else 100

    # Information box (native container + proper LaTeX rendering)
    with st.container(border=True):
        st.markdown('<div class="subheader">How it is calculated</div>', unsafe_allow_html=True)
        st.latex(r"\mathrm{NPV} \;=\; CF_0 \;+\; \frac{CF_1}{(1+r)^1} \;+\; \frac{CF_2}{(1+r)^2} \;+\; \cdots \;+\; \frac{CF_n}{(1+r)^n}")
        st.markdown(
            "Where **CF** is the cash flow in period *t*, **r** the discount rate "
            "and **n** the number of periods.\n\n"
            "The **IRR** is the discount rate where NPV = 0."
        )

# Define a function to compute NPV
def compute_npv(cash_flows, r):
    return sum(cf / ((1 + r) ** t) for t, cf in enumerate(cash_flows))

# Function to find multiple IRRs
def find_multiple_irrs(cash_flows, rate_min=0.0001, rate_max=0.9999, precision=0.0001):
    """Find multiple IRRs if they exist by identifying zero-crossings in the NPV function."""
    # Generate a dense set of rates for precise zero detection
    dense_rates = np.linspace(rate_min, rate_max, 10000)
    dense_npvs = [compute_npv(cash_flows, r) for r in dense_rates]

    # Find where the NPV changes sign (zero crossings)
    zero_crossings = []
    for i in range(1, len(dense_npvs)):
        if dense_npvs[i-1] * dense_npvs[i] <= 0:  # Sign change detected
            # Binary search to find more precise IRR
            low, high = dense_rates[i-1], dense_rates[i]
            while high - low > precision:
                mid = (low + high) / 2
                npv_mid = compute_npv(cash_flows, mid)
                if npv_mid * compute_npv(cash_flows, low) <= 0:
                    high = mid
                else:
                    low = mid
            zero_crossings.append((low + high) / 2)

    # Count sign changes in cash flows to check if multiple IRRs are theoretically possible
    sign_changes = sum(1 for i in range(1, len(cash_flows)) if cash_flows[i-1] * cash_flows[i] < 0)

    # Filter out very close values (could be duplicates due to numerical precision)
    if len(zero_crossings) > 1:
        filtered = [zero_crossings[0]]
        for irr in zero_crossings[1:]:
            if min(abs(irr - existing) for existing in filtered) > 0.01:  # 1% difference threshold
                filtered.append(irr)
        zero_crossings = filtered

    return zero_crossings, sign_changes

if valid_input:
    # Generate a set of discount rates to evaluate
    rates = np.linspace(min_rate_dec, max_rate_dec, num_points)
    npv_values = [compute_npv(cash_flows, r) for r in rates]

    # Find multiple IRRs if they exist
    irrs, sign_changes = find_multiple_irrs(cash_flows)

    # Check if we found any valid IRRs
    irr_valid = len(irrs) > 0
    multiple_irrs = len(irrs) > 1

    # Also try numpy_financial's IRR method as a backup
    try:
        npf_irr = npf.irr(cash_flows)
        # Add this IRR if it's not already in our list (within a tolerance)
        if irr_valid and all(abs(npf_irr - irr) > 0.01 for irr in irrs):
            irrs.append(npf_irr)
        elif not irr_valid:
            irrs = [npf_irr]
            irr_valid = True
    except Exception:
        # Our custom algorithm may have found IRRs even if numpy_financial didn't
        pass

    # Sort IRRs for display purposes
    if irr_valid:
        irrs.sort()
        # Convert to percentages
        irrs_percent = [irr * 100 for irr in irrs]

    with col_right:
        # Card for NPV visualization
        with st.container(border=True):
            # Create the plotly figure. Colours, fonts, gridlines, margins and
            # the legend come from the shared gomba template, so this chart
            # matches the rest of the suite; only genuinely chart-specific
            # settings are set here.
            fig = go.Figure()

            # Add the NPV curve
            fig.add_trace(go.Scatter(
                x=rates * 100,
                y=npv_values,
                mode='lines',
                name='NPV Curve',
                line=dict(color=NAVY, width=3),
                hovertemplate='Rate: %{x:.2f}%<br>NPV: €%{y:.2f}<extra></extra>'
            ))

            # Add zero line
            fig.add_shape(
                type="line",
                x0=min_rate,
                y0=0,
                x1=max_rate,
                y1=0,
                line=dict(
                    color=SLATE,
                    width=1,
                    dash="dash",
                )
            )

            # If IRRs are computed and lie within the selected discount rate range, mark them
            if irr_valid:
                for idx, (irr, irr_percent) in enumerate(zip(irrs, irrs_percent)):
                    if min_rate <= irr_percent <= max_rate:
                        color = IRR_COLORS[idx % len(IRR_COLORS)]
                        # Number the IRRs only when there is more than one
                        irr_label = "IRR" if len(irrs) == 1 else f"IRR {idx+1}"
                        npv_at_irr = compute_npv(cash_flows, irr)

                        # Add IRR point (no legend entry — the annotation labels it)
                        fig.add_trace(go.Scatter(
                            x=[irr_percent],
                            y=[npv_at_irr],
                            mode='markers',
                            marker=dict(size=12, color=color, symbol='circle'),
                            showlegend=False,
                            hovertemplate=irr_label + ': %{x:.2f}%<br>NPV: €%{y:.2f}<extra></extra>'
                        ))

                        # Add IRR vertical line
                        fig.add_shape(
                            type="line",
                            x0=irr_percent,
                            y0=min(npv_values) if min(npv_values) < 0 else 0,
                            x1=irr_percent,
                            y1=0,
                            line=dict(
                                color=color,
                                width=1,
                                dash="dash",
                            )
                        )

                        # Add IRR annotation
                        fig.add_annotation(
                            x=irr_percent,
                            y=0,
                            text=f"{irr_label}: {irr_percent:.2f}%",
                            showarrow=True,
                            arrowhead=2,
                            arrowsize=1,
                            arrowwidth=2,
                            arrowcolor=color,
                            ax=0,
                            ay=-40 - (idx * 30),  # Stagger annotations
                            bordercolor=color,
                            borderwidth=2,
                            borderpad=8,
                            bgcolor="white",
                            opacity=0.8,
                            font=dict(color=color, size=14)
                        )

            # Only chart-specific settings here; the shared gomba template
            # supplies palette, fonts, gridlines, margins and legend styling.
            fig.update_layout(
                title=dict(text="NPV vs. Discount Rate"),
                yaxis=dict(tickformat=','),
                height=650,
            )

            # Display the chart — camera button produces PNG (this is a Plotly.js limitation)
            st.plotly_chart(fig, width='stretch', config={
                'toImageButtonOptions': {
                    'format': 'png',
                    'filename': 'npv_irr_chart',
                    'width': 1200,
                    'height': 650,
                    'scale': 3
                }
            })

            # --- Client-side export via embedded HTML with Plotly.js ---
            # This approach runs entirely in the browser — no kaleido or Chrome needed
            svg_download_button(fig, filename="npv_irr_chart", key="npv")

        # Results section
        with st.container(border=True):
            st.markdown('<div class="subheader">Results</div>', unsafe_allow_html=True)

            if irr_valid:
                # Calculate NPV at a common discount rate (10%)
                standard_rate = 0.10  # 10%
                npv_at_standard = compute_npv(cash_flows, standard_rate)

                if multiple_irrs:
                    irr_list = ", ".join(f"{irr:.2f}%" for irr in irrs_percent)
                    st.warning(
                        f"**Multiple Internal Rates of Return (IRRs) found:** {irr_list}\n\n"
                        f"*This project has {len(irrs)} discount rates at which NPV equals zero.*\n\n"
                        f"**NPV at 10% discount rate:** €{npv_at_standard:,.2f}\n\n"
                        f"**Note:** Multiple IRRs indicate a complex investment pattern. "
                        f"When multiple IRRs exist, the decision to accept or reject the project "
                        f"should consider additional factors beyond just IRR.\n\n"
                        f"**Cash flow sign changes:** {sign_changes} (multiple sign changes can lead to multiple IRRs)",
                        icon="⚠️"
                    )
                else:
                    st.success(
                        f"**Internal Rate of Return (IRR):** {irrs_percent[0]:.2f}%\n\n"
                        f"*The discount rate at which NPV equals zero*\n\n"
                        f"**NPV at 10% discount rate:** €{npv_at_standard:,.2f}",
                        icon="✅"
                    )

                if not multiple_irrs and sign_changes > 1:
                    st.info(f"**Cash flow sign changes:** {sign_changes}. Multiple sign changes can lead to multiple IRRs.", icon="ℹ️")
            else:
                st.error(
                    "**No valid IRR found within the given range.**\n\n"
                    "This usually happens when the cash flows don't change sign (from negative "
                    "to positive or vice versa) or when all IRRs fall outside the selected discount rate range.",
                    icon="❌"
                )

        # Add additional information about the results
        with st.expander("📈 NPV Interpretation", expanded=False):
            st.markdown("""
            ### Interpreting NPV Results

            - **Positive NPV**: The investment adds value, and should be accepted
            - **Negative NPV**: The investment subtracts value, and should be rejected
            - **Zero NPV**: The investment breaks even

            ### Decision Rule

            Accept investment opportunities with positive NPVs at your required rate of return.
            When comparing mutually exclusive projects, choose the one with the highest NPV.
            """)

        with st.expander("💰 IRR Interpretation", expanded=False):
            st.markdown("""
            ### Interpreting IRR Results

            The IRR is the discount rate that makes the NPV equal to zero. It represents the annualized effective return rate:

            - If IRR > Required Rate of Return: Accept the project
            - If IRR < Required Rate of Return: Reject the project

            ### Multiple IRRs

            When cash flows change sign more than once (e.g., negative, then positive, then negative again),
            multiple IRRs can exist. This happens in projects with:

            - Large maintenance costs or decommissioning expenses later in the project
            - Projects with multiple phases of investment and returns
            - Unconventional cash flow patterns

            In such cases, the IRR decision rule becomes ambiguous, and it's better to rely on the NPV method.

            ### Limitations

            - Multiple IRRs can exist if cash flows change sign more than once
            - IRR may give misleading results when comparing mutually exclusive projects
            - The simple IRR won't work, if the discount rate changes over time
            """)

# Footer
st.markdown(
    f'<div class="footer">NPV and IRR Visualizer&nbsp;|&nbsp;Developed by '
    f'Prof.&nbsp;Marc&nbsp;Goergen&nbsp;with the help of&nbsp;ChatGPT, '
    f'Perplexity&nbsp;and&nbsp;Claude</div>',
    unsafe_allow_html=True,
)

# end of file

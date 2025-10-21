import streamlit as st
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]  
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))



from graphics.graphic import Graphic, Side, GraphicConfig
from iolib.paths import get_base_dir


BASE_DIR = get_base_dir() 

def configure_page() -> None:
    st.set_page_config(page_title="syNNchro", page_icon="app/assets/icon.ico", layout = "wide")

def configure_overview() -> None:
    st.markdown("<h2 style='text-align: center;'>syNNchro</h2>", unsafe_allow_html=True)


def configure_sidebar() -> tuple[Path, Side]:
    side: Side = st.sidebar.radio(
        "Side",
        options=[Side.BLUE, Side.RED, Side.BOTH],
        format_func=lambda s: s.value.capitalize(),
        key="side",
    )
    print(BASE_DIR)
    options = list_subfolders_sorted(BASE_DIR)
    if not options:
        st.sidebar.error(f"No folders found in: {BASE_DIR}")
        st.stop()
    
    labels = [label for label, _ in options]
    selection = st.sidebar.selectbox("Choose a folder (most recent first):", labels, index=0)
    path = dict(options)[selection]


    if st.sidebar.button("🔄 Refresh list"):
        list_subfolders_sorted.clear()

    return side, path


def plot_graph(path: Path, side: Side ) -> None:
    path = path / "players.csv"
    cfg = GraphicConfig(side=side)
    g = Graphic.from_file(path, config=cfg)
    fig_player = g.build_chart_player_at_fountain() ; fig_count = g.build_chart_fountain_counts_interactive()
    top = st.container() ; bottom = st.container() 
    with top:
        st.plotly_chart(fig_player, use_container_width=True)
    with bottom:
        st.plotly_chart(fig_count,  use_container_width=True)


@st.cache_data(show_spinner=False)
def list_subfolders_sorted(root: Path) -> list[Path]:
    """
    Return a list of (label, path) for each immediate subfolder of `root`,
    sorted by most recent modification time (descending).
    """
    if not root.exists():
        return []

    rows = []
    for p in root.iterdir():
        if p.is_dir():
            try:
                mtime = p.stat().st_mtime
            except OSError:
                # If we can't stat a folder, push it to the end
                mtime = 0.0
            label = f'{p.name}'
            rows.append((label, p, mtime))

    # Sort by mtime descending; tie-break alphabetically by name
    rows.sort(key=lambda r: (r[2], r[1].name.lower()), reverse=True)
    # Return just  path for the selectbox
    return [ (label, path) for  label, path, _ in rows]



def main() -> None:
    configure_page()
    configure_overview()
    side, path = configure_sidebar()
    plot_graph(path, side)




if __name__ == "__main__": 
    main()
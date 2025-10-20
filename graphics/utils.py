import colorsys
import numpy as np


def _hsl_palette(n, hue_deg, s=0.70, l_min=0.35, l_max=0.78):
    """Return n hex colors with constant hue, varied lightness for separation.""" 
    n = max(1, int(n))
    ls = np.linspace(l_min, l_max, n)
    colors = []
    for l in ls:
        r, g, b = colorsys.hls_to_rgb(hue_deg/360.0, l, s)
        colors.append('#%02x%02x%02x' % (int(r*255), int(g*255), int(b*255)))
    return colors

def _format_mmss_array(seconds_array):
    secs = np.asarray(seconds_array, dtype=float)
    secs = np.where(np.isfinite(secs), secs, 0.0)
    secs = np.clip(secs, 0, None)
    mm = (secs // 60).astype(int)
    ss = (secs % 60).astype(int)
    return [f"{m:02d}:{s:02d}" for m, s in zip(mm, ss)]
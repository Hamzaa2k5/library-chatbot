(function () {
  const KEY = "libmanage_theme_v2";
  const DEFAULT_PALETTE = "default";
  const PALETTES = Object.freeze({
    default: { label: "Default Blue" },
    ocean: { label: "Ocean" },
    emerald: { label: "Emerald" },
    amber: { label: "Amber" },
    rose: { label: "Rose" },
    slate: { label: "Slate" },
  });

  function normalizePalette(value) {
    const name = String(value || "").trim().toLowerCase();
    return Object.prototype.hasOwnProperty.call(PALETTES, name) ? name : DEFAULT_PALETTE;
  }

  function read() {
    try {
      const raw = JSON.parse(localStorage.getItem(KEY) || "{}");
      return { palette: normalizePalette(raw.palette) };
    } catch (_err) {
      return { palette: DEFAULT_PALETTE };
    }
  }

  function write(state) {
    const normalized = { palette: normalizePalette(state?.palette) };
    localStorage.setItem(KEY, JSON.stringify(normalized));
    return normalized;
  }

  function apply(state) {
    const target = state || read();
    const palette = normalizePalette(target.palette);
    document.documentElement.setAttribute("data-app-palette", palette);
    return { palette };
  }

  function init() {
    return apply(read());
  }

  function setPalette(palette) {
    const next = write({ palette });
    return apply(next);
  }

  window.APP_THEME = {
    KEY,
    DEFAULT_PALETTE,
    PALETTES,
    normalizePalette,
    read,
    write,
    apply,
    init,
    setPalette,
  };

  try {
    init();
  } catch (_err) {
    // no-op
  }
})();

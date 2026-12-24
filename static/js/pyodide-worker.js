/* Isolated Pyodide WebAssembly Worker for in-browser Python execution. */
"use strict";

const PYODIDE_BASE_URL = "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/";
const PYODIDE_SCRIPT_URL = `${PYODIDE_BASE_URL}pyodide.js`;
const MAX_CAPTURE_CHARS = 200000;

let pyodidePromise = null;
let pyodideInstance = null;
let matplotlibLoaded = false;
let numpyLoaded = false;

function codeNeedsMatplotlib(code) {
  const src = String(code || "");
  return /(?:^|[\r\n;])\s*(?:import\s+(?:[\w.,\s]*\b)?(?:matplotlib|pylab)\b|from\s+(?:matplotlib|pylab)(?:\.[\w.]*)?\s+import\b)/m.test(
    src
  );
}

function codeNeedsNumpy(code) {
  const src = String(code || "");
  return /(?:^|[\r\n;])\s*(?:import\s+(?:[\w.,\s]*\b)?numpy\b|from\s+numpy(?:\.[\w.]*)?\s+import\b)/m.test(
    src
  );
}

async function ensurePyodide() {
  if (pyodideInstance) return pyodideInstance;
  if (!pyodidePromise) {
    pyodidePromise = (async () => {
      importScripts(PYODIDE_SCRIPT_URL);
      if (typeof loadPyodide !== "function") {
        throw new Error("Pyodide loader failed to initialize from CDN.");
      }
      const instance = await loadPyodide({ indexURL: PYODIDE_BASE_URL });
      pyodideInstance = instance;
      return instance;
    })();
  }
  try {
    return await pyodidePromise;
  } catch (err) {
    pyodidePromise = null;
    pyodideInstance = null;
    throw err;
  }
}

function buildPythonRunnerScript() {
  return [
    "import base64",
    "import builtins",
    "import io",
    "import json",
    "import sys",
    "import traceback",
    "",
    "class _CappedStream(io.StringIO):",
    "    def __init__(self, limit):",
    "        super().__init__()",
    "        self._limit = limit",
    "        self._count = 0",
    "        self._truncated = False",
    "",
    "    def write(self, s):",
    "        if not isinstance(s, str):",
    "            s = str(s)",
    "        if not s or self._truncated:",
    "            return 0",
    "        remaining = self._limit - self._count",
    "        if remaining <= 0:",
    "            self._truncated = True",
    "            super().write('\\n...[output truncated]...')",
    "            return 0",
    "        if len(s) > remaining:",
    "            super().write(s[:remaining])",
    "            super().write('\\n...[output truncated]...')",
    "            self._count = self._limit",
    "            self._truncated = True",
    "            return remaining",
    "        self._count += len(s)",
    "        return super().write(s)",
    "",
    "def _ilkor_save_open_figures(plt_mod, captured_images, captured_svgs, dpi=150, include_svg=False):",
    "    if plt_mod is None:",
    "        return",
    "    fig_nums = list(plt_mod.get_fignums())",
    "    if not fig_nums:",
    "        return",
    "    for fnum in fig_nums:",
    "        fig = plt_mod.figure(fnum)",
    "        buf = io.BytesIO()",
    "        try:",
    "            fig.savefig(buf, format='png', dpi=dpi, bbox_inches='tight')",
    "            encoded = base64.b64encode(buf.getvalue()).decode('ascii')",
    "            captured_images.append('data:image/png;base64,' + encoded)",
    "        finally:",
    "            buf.close()",
    "        if include_svg:",
    "            svg_buf = io.StringIO()",
    "            try:",
    "                fig.savefig(svg_buf, format='svg', bbox_inches='tight')",
    "                captured_svgs.append(svg_buf.getvalue())",
    "            finally:",
    "                svg_buf.close()",
    "    plt_mod.close('all')",
    "",
    "def _ilkor_run_user_code(source_code, stdin_lines, enable_matplotlib=False, dpi=150, include_svg=False):",
    "    out_buf = _CappedStream(" + MAX_CAPTURE_CHARS + ")",
    "    err_buf = _CappedStream(" + MAX_CAPTURE_CHARS + ")",
    "    orig_stdout = sys.stdout",
    "    orig_stderr = sys.stderr",
    "    orig_input = builtins.input",
    "    queued = list(stdin_lines) if isinstance(stdin_lines, list) else []",
    "    error_msg = ''",
    "    captured_images = []",
    "    captured_svgs = []",
    "    safe_dpi = int(dpi) if isinstance(dpi, (int, float)) else 150",
    "    safe_dpi = max(72, min(600, safe_dpi))",
    "    want_svg = bool(include_svg)",
    "    plt_mod = None",
    "    orig_show = None",
    "",
    "    def _safe_input(prompt=''):",
    "        if prompt:",
    "            out_buf.write(str(prompt))",
    "        if queued:",
    "            val = str(queued.pop(0))",
    "            out_buf.write(val + '\\n')",
    "            return val",
    "        raise RuntimeError('Interactive input() is not supported in browser Python console.')",
    "",
    "    sys.stdout = out_buf",
    "    sys.stderr = err_buf",
    "    builtins.input = _safe_input",
    "    namespace = {'__name__': '__main__'}",
    "    try:",
    "        if enable_matplotlib or ('matplotlib' in sys.modules) or ('matplotlib.pyplot' in sys.modules):",
    "            import matplotlib",
    "            matplotlib.use('Agg', force=True)",
    "            import matplotlib.pyplot as _ilkor_plt",
    "            plt_mod = _ilkor_plt",
    "            plt_mod.close('all')",
    "            orig_show = plt_mod.show",
    "            plt_mod.show = lambda *args, **kwargs: _ilkor_save_open_figures(plt_mod, captured_images, captured_svgs, safe_dpi, want_svg)",
    "        compiled = compile(source_code, '<ilkor_python>', 'exec')",
    "        exec(compiled, namespace, namespace)",
    "        if plt_mod is None and 'matplotlib.pyplot' in sys.modules:",
    "            plt_mod = sys.modules['matplotlib.pyplot']",
    "        if plt_mod is not None:",
    "            _ilkor_save_open_figures(plt_mod, captured_images, captured_svgs, safe_dpi, want_svg)",
    "    except Exception:",
    "        err_buf.write(traceback.format_exc())",
    "        error_msg = 'Execution error'",
    "    finally:",
    "        if plt_mod is not None:",
    "            try:",
    "                if orig_show is not None:",
    "                    plt_mod.show = orig_show",
    "                plt_mod.close('all')",
    "            except Exception:",
    "                pass",
    "        sys.stdout = orig_stdout",
    "        sys.stderr = orig_stderr",
    "        builtins.input = orig_input",
    "",
    "    return json.dumps({",
    "        'stdout': out_buf.getvalue(),",
    "        'stderr': err_buf.getvalue(),",
    "        'error': error_msg,",
    "        'images': captured_images,",
    "        'svgs': captured_svgs,",
    "    })",
  ].join("\n");
}

let runnerRegistered = false;

self.onmessage = async (event) => {
  const payload = event && event.data ? event.data : {};
  if (payload.type !== "run") return;

  const runId = payload.runId;
  const code = typeof payload.code === "string" ? payload.code : "";
  const stdinLines = Array.isArray(payload.stdinLines) ? payload.stdinLines : [];

  let pyodide = null;
  try {
    if (!pyodideInstance) {
      self.postMessage({ type: "status", status: "loading", runId });
      pyodide = await ensurePyodide();
    } else {
      pyodide = pyodideInstance;
    }
  } catch (loadErr) {
    self.postMessage({
      type: "error",
      runId,
      stdout: "",
      stderr: "",
      error: (loadErr && loadErr.message) || "Failed to load Python runtime.",
      durationMs: 0,
      loadError: true,
    });
    return;
  }

  const needsMatplotlib = codeNeedsMatplotlib(code);
  const needsNumpy = codeNeedsNumpy(code);
  const rawDpi = Number(payload.dpi);
  const dpi = Number.isFinite(rawDpi) ? Math.max(72, Math.min(600, Math.round(rawDpi))) : 150;
  const includeSvg = Boolean(payload.include_svg || payload.includeSvg);
  const startedAt = typeof performance !== "undefined" ? performance.now() : Date.now();

  try {
    if (needsMatplotlib && needsNumpy && (!matplotlibLoaded || !numpyLoaded)) {
      self.postMessage({ type: "status", status: "loading_matplotlib", runId });
      await pyodide.loadPackage(["matplotlib", "numpy"]);
      matplotlibLoaded = true;
      numpyLoaded = true;
    } else if (needsMatplotlib && !matplotlibLoaded) {
      self.postMessage({ type: "status", status: "loading_matplotlib", runId });
      await pyodide.loadPackage("matplotlib");
      matplotlibLoaded = true;
      numpyLoaded = true;
    } else if (needsNumpy && !numpyLoaded) {
      self.postMessage({ type: "status", status: "loading_matplotlib", runId });
      await pyodide.loadPackage("numpy");
      numpyLoaded = true;
    }

    self.postMessage({ type: "status", status: "running", runId });

    if (!runnerRegistered) {
      await pyodide.runPythonAsync(buildPythonRunnerScript());
      runnerRegistered = true;
    }

    pyodide.globals.set("__ilkor_user_code", code);
    pyodide.globals.set("__ilkor_stdin_lines", pyodide.toPy(stdinLines));
    pyodide.globals.set(
      "__ilkor_enable_matplotlib",
      Boolean(needsMatplotlib || matplotlibLoaded)
    );
    pyodide.globals.set("__ilkor_dpi", dpi);
    pyodide.globals.set("__ilkor_include_svg", includeSvg);

    const resultJson = await pyodide.runPythonAsync(
      "_ilkor_run_user_code(__ilkor_user_code, __ilkor_stdin_lines, __ilkor_enable_matplotlib, __ilkor_dpi, __ilkor_include_svg)"
    );

    const parsed = JSON.parse(String(resultJson || "{}"));
    const endedAt = typeof performance !== "undefined" ? performance.now() : Date.now();
    const durationMs = Math.max(0, Math.round(endedAt - startedAt));
    const stdout = typeof parsed.stdout === "string" ? parsed.stdout : "";
    const stderr = typeof parsed.stderr === "string" ? parsed.stderr : "";
    const error = typeof parsed.error === "string" ? parsed.error : "";
    const images = Array.isArray(parsed.images) ? parsed.images : [];
    const svgs = Array.isArray(parsed.svgs) ? parsed.svgs : [];

    if (error || (stderr && images.length === 0)) {
      self.postMessage({
        type: "error",
        runId,
        stdout,
        stderr,
        error,
        images,
        svgs,
        durationMs,
        loadError: false,
      });
    } else {
      self.postMessage({
        type: "done",
        runId,
        stdout,
        stderr,
        images,
        svgs,
        durationMs,
      });
    }
  } catch (execErr) {
    const endedAt = typeof performance !== "undefined" ? performance.now() : Date.now();
    const durationMs = Math.max(0, Math.round(endedAt - startedAt));
    self.postMessage({
      type: "error",
      runId,
      stdout: "",
      stderr: (execErr && execErr.message) || String(execErr),
      error: (execErr && execErr.message) || "Execution error",
      images: [],
      svgs: [],
      durationMs,
      loadError: false,
    });
  } finally {
    try {
      pyodide.globals.delete("__ilkor_user_code");
      pyodide.globals.delete("__ilkor_stdin_lines");
      pyodide.globals.delete("__ilkor_enable_matplotlib");
      pyodide.globals.delete("__ilkor_dpi");
      pyodide.globals.delete("__ilkor_include_svg");
    } catch {
      // Ignore cleanup errors
    }
  }
};

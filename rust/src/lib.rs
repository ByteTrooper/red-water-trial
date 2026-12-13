//! Port of redwater/bargein.py. Python stays the reference; parity tests compare both.
use pyo3::prelude::*;
use pyo3::types::PyDict;
use std::collections::VecDeque;

/// RMS of int16 LE mono PCM, 0..1. Integer sum is exact, so it matches Python bit for bit.
fn rms(pcm: &[u8]) -> f64 {
    let n = pcm.len() / 2;
    if n == 0 {
        return 0.0;
    }
    let mut sum: i64 = 0;
    for c in pcm[..n * 2].chunks_exact(2) {
        let s = i16::from_le_bytes([c[0], c[1]]) as i64;
        sum += s * s;
    }
    (sum as f64 / n as f64).sqrt() / 32768.0
}

#[pyfunction]
fn frame_rms(pcm: &[u8]) -> f64 {
    rms(pcm)
}

/// Round like Python's round(x, 4): correctly rounded decimal of the binary value.
fn r4(x: f64) -> f64 {
    format!("{:.4}", x).parse().unwrap_or(x)
}

struct Ev {
    t_ms: f64,
    detected_ms: f64,
    rms: f64,
    floor: f64,
}

#[pyclass]
struct Detector {
    #[pyo3(get, set)]
    threshold: f64,
    #[pyo3(get, set)]
    hangover_frames: i64,
    #[pyo3(get, set)]
    rise_frames: i64,
    #[pyo3(get, set)]
    mode: String,
    #[pyo3(get)]
    noise_floor: f64,
    history: VecDeque<f64>,
    #[pyo3(get, set)]
    warmup_frames: i64,
    #[pyo3(get, set)]
    warmup_boost: f64,
    play_frames: i64,
    was_playing: bool,
    rise_start_ms: Option<f64>,
    over: i64,
    quiet: i64,
    speaking: bool,
    events: Vec<Ev>,
}

impl Detector {
    fn step(&mut self, rms: f64, playing: bool, t_ms: f64) -> Option<Ev> {
        if playing && !self.was_playing {
            // keep the last 200 ms of room, forget the rest
            while self.history.len() > 10 {
                self.history.pop_front();
            }
            self.play_frames = 0;
            self.over = 0;
            self.speaking = false;
        }
        self.was_playing = playing;
        if playing {
            self.play_frames += 1;
        }
        self.history.push_back(rms);
        if self.history.len() > 50 {
            self.history.pop_front();
        }
        // baseline = median of frames before the last two
        let mut base: Vec<f64> = self.history.iter().take(self.history.len() - 2.min(self.history.len())).copied().collect();
        base.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        self.noise_floor = if base.is_empty() { 0.004 } else { base[base.len() / 2] };
        let mut effective = if base.len() < 8 {
            (self.threshold * 3.0).max(1.6 * self.noise_floor)
        } else if self.mode == "before" {
            self.threshold
        } else {
            self.threshold.max(1.6 * self.noise_floor)
        };

        // Suppress the onset of our own playback while the echo path settles.
        if playing && self.mode == "after" && self.play_frames <= self.warmup_frames {
            effective = effective.max(self.threshold * self.warmup_boost);
        }
        if rms > effective {
            if self.over == 0 {
                self.rise_start_ms = Some(t_ms);
            }
            self.over += 1;
            self.quiet = 0;
        } else {
            self.quiet += 1;
            if self.quiet >= self.hangover_frames {
                self.over = 0;
            }
        }
        let needed = if self.mode == "before" { 1 } else { self.rise_frames };
        if playing && !self.speaking && self.over >= needed {
            self.speaking = true;
            let ev = Ev {
                t_ms: self.rise_start_ms.unwrap_or(t_ms),
                detected_ms: t_ms,
                rms: r4(rms),
                floor: r4(self.noise_floor),
            };
            return Some(ev);
        }
        if !playing {
            self.speaking = false;
            self.rise_start_ms = None;
        }
        None
    }

    fn to_dict<'py>(&self, py: Python<'py>, e: &Ev) -> PyResult<Bound<'py, PyDict>> {
        let d = PyDict::new(py);
        d.set_item("type", "cut_in")?;
        d.set_item("t_ms", e.t_ms)?;
        d.set_item("detected_ms", e.detected_ms)?;
        d.set_item("rms", e.rms)?;
        d.set_item("floor", e.floor)?;
        d.set_item("mode", &self.mode)?;
        Ok(d)
    }
}

#[pymethods]
impl Detector {
    #[new]
    #[pyo3(signature = (threshold=0.020, hangover_frames=3, rise_frames=2, mode="after".to_string(), floor_window=50, floor_percentile=0.2, noise_floor=0.004, warmup_frames=14, warmup_boost=3.0))]
    fn new(threshold: f64, hangover_frames: i64, rise_frames: i64, mode: String,
           floor_window: i64, floor_percentile: f64, noise_floor: f64,
           warmup_frames: i64, warmup_boost: f64) -> Self {
        let _ = (floor_window, floor_percentile); // unused in the Python reference too
        Detector { threshold, hangover_frames, rise_frames, mode, noise_floor,
                   warmup_frames, warmup_boost, play_frames: 0,
                   history: VecDeque::new(), was_playing: false, rise_start_ms: None,
                   over: 0, quiet: 0, speaking: false, events: Vec::new() }
    }

    fn observe<'py>(&mut self, py: Python<'py>, rms: f64, playing: bool, t_ms: f64)
        -> PyResult<Option<Bound<'py, PyDict>>> {
        match self.step(rms, playing, t_ms) {
            Some(e) => {
                let d = self.to_dict(py, &e)?;
                self.events.push(e);
                Ok(Some(d))
            }
            None => Ok(None),
        }
    }

    /// Whole-buffer path: split into frames, energy + detector in one call.
    #[pyo3(signature = (pcm, playing, t0=0.0, frame_ms=20.0, frame_bytes=640))]
    fn feed<'py>(&mut self, py: Python<'py>, pcm: &[u8], playing: bool, t0: f64,
                 frame_ms: f64, frame_bytes: usize) -> PyResult<Vec<Bound<'py, PyDict>>> {
        let mut out = Vec::new();
        let mut t = t0;
        for f in pcm.chunks(frame_bytes) {
            t += frame_ms;
            if let Some(e) = self.step(rms(f), playing, t) {
                out.push(self.to_dict(py, &e)?);
                self.events.push(e);
            }
        }
        Ok(out)
    }

    #[getter]
    fn events<'py>(&self, py: Python<'py>) -> PyResult<Vec<Bound<'py, PyDict>>> {
        self.events.iter().map(|e| self.to_dict(py, e)).collect()
    }
}

#[pymodule]
fn redwater_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Detector>()?;
    m.add_function(wrap_pyfunction!(frame_rms, m)?)?;
    Ok(())
}

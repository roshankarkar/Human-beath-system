"""
breath_system.py
Educational demo: show a simple 'human breath system' with an age-based breath-hold predictor
and an interactive Tkinter app to time a user's breath-hold.

Run: python breath_system.py

Notes:
 - This is not medical advice. The age-based model is a simple heuristic to demonstrate
   how one might map age -> expected breath-hold ranges, not an evidence-based clinical rule.
 - Use responsibly. Stop if you feel faint/dizzy.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import time
import threading
import math

# ----------------------------
# Predictive model (heuristic)
# ----------------------------
def predict_breath_hold_seconds(age):
    """
    Return (median_seconds, lower_bound, upper_bound) as a heuristic prediction
    based on age.
    Model idea (heuristic):
     - children (<10): lower baseline (15-30s)
     - teens (10-20): increasing with growth (20-50s)
     - young adults (20-40): peak ability (50-70s)
     - middle age (40-60): moderate decline (40-60s)
     - seniors (60+): lower (25-45s)
    We add ±30% variability to give a range.
    """
    try:
        age = float(age)
    except Exception:
        return None

    if age < 0: age = 0

    if age < 10:
        median = 22
    elif age < 20:
        # linear from 22 -> 50
        median = 22 + (age - 10) * (28 / 10)
    elif age < 40:
        # 50 -> 62
        median = 50 + (age - 20) * (12 / 20)
    elif age < 60:
        # 62 -> 48
        median = 62 - (age - 40) * (14 / 20)
    else:
        # 48 -> 35 as age increases 60->90
        capped_age = min(age, 90)
        median = 48 - (capped_age - 60) * (13 / 30)

    # variability: ±30%
    lower = max(5, median * 0.7)
    upper = median * 1.3
    return (round(median, 1), round(lower, 1), round(upper, 1))

# ----------------------------
# Tkinter UI and animation
# ----------------------------
class BreathApp:
    def __init__(self, root):
        self.root = root
        root.title("Human Breath System — Age vs Breath-hold Demo")

        # top frame: age input and prediction
        top = ttk.Frame(root, padding=10)
        top.pack(fill="x")

        ttk.Label(top, text="Enter age (years):").grid(row=0, column=0, sticky="w")
        self.age_var = tk.StringVar(value="25")
        self.age_entry = ttk.Entry(top, textvariable=self.age_var, width=8)
        self.age_entry.grid(row=0, column=1, sticky="w", padx=(6, 12))

        self.predict_btn = ttk.Button(top, text="Predict Breath-hold", command=self.show_prediction)
        self.predict_btn.grid(row=0, column=2, sticky="w")

        self.pred_label = ttk.Label(top, text="Prediction: —")
        self.pred_label.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6,0))

        # animation canvas
        canvas_frame = ttk.Frame(root, padding=10)
        canvas_frame.pack()
        self.canvas = tk.Canvas(canvas_frame, width=360, height=220, bg="white")
        self.canvas.pack()

        # draw static chest outline
        self._draw_static_chest()

        # controls: breathing guidance, start/stop
        ctrl = ttk.Frame(root, padding=10)
        ctrl.pack(fill="x")

        self.guide_label = ttk.Label(ctrl, text="Guide: Click 'Start Breathing Cycle' to begin.")
        self.guide_label.grid(row=0, column=0, columnspan=3, sticky="w")

        self.start_breath_btn = ttk.Button(ctrl, text="Start Breathing Cycle", command=self.start_breathing_cycle)
        self.start_breath_btn.grid(row=1, column=0, pady=(6,0))

        self.start_test_btn = ttk.Button(ctrl, text="Start Breath-hold Test", command=self.prepare_start_test)
        self.start_test_btn.grid(row=1, column=1, padx=6, pady=(6,0))

        self.stop_btn = ttk.Button(ctrl, text="Stop (End Test)", command=self.stop_test, state="disabled")
        self.stop_btn.grid(row=1, column=2, pady=(6,0))

        # timer label
        self.timer_var = tk.StringVar(value="Timer: 0.0 s")
        self.timer_label = ttk.Label(ctrl, textvariable=self.timer_var, font=("Helvetica", 12, "bold"))
        self.timer_label.grid(row=2, column=0, columnspan=3, pady=(8,0))

        # bindings
        root.bind("<space>", self.space_toggle)  # space key toggles start/stop test

        # animation / test state
        self.animating = False
        self.breathing_phase = "idle"  # idle, inhale, exhale, hold
        self.lung_oval = None
        self.animation_after_id = None

        # breath-hold test timing
        self.test_running = False
        self.test_start_time = None
        self.test_timer_update_id = None

        # initial prediction
        self.show_prediction()

    def _draw_static_chest(self):
        c = self.canvas
        c.delete("all")
        # chest rectangle/background
        c.create_rectangle(30, 20, 330, 200, outline="#333", width=2, fill="#f7f7f7")
        # neck
        c.create_rectangle(170, 0, 190, 20, fill="#f3d7b6", outline="#333")
        # lungs placeholder: two ovals we'll animate
        # save coordinates for reference
        self.left_lung_coords = (80, 50, 170, 170)
        self.right_lung_coords = (190, 50, 280, 170)
        # draw initial lungs (semi-transparent-like fill)
        self.left_lung = c.create_oval(*self.left_lung_coords, fill="#cfefff", outline="#1a8fb8", width=2)
        self.right_lung = c.create_oval(*self.right_lung_coords, fill="#cfefff", outline="#1a8fb8", width=2)
        # trachea and bronchi (simple)
        c.create_line(180, 20, 180, 60, width=8, fill="#f3d7b6")
        c.create_line(180, 60, 140, 100, width=6, fill="#f3d7b6")
        c.create_line(180, 60, 220, 100, width=6, fill="#f3d7b6")
        # heart-ish
        c.create_oval(150, 90, 210, 150, fill="#ffdcdf", outline="#c24a59")

    def show_prediction(self):
        age = self.age_var.get()
        res = predict_breath_hold_seconds(age)
        if res is None:
            self.pred_label.config(text="Prediction: enter a valid number for age.")
            return
        median, lo, hi = res
        text = f"Predicted median breath-hold ≈ {median} s (typical range {lo}–{hi} s)."
        text += "  (Heuristic model; for demo only.)"
        self.pred_label.config(text=text)

    # -------------------------
    # Breathing animation logic
    # -------------------------
    def start_breathing_cycle(self):
        if self.animating:
            return
        self.animating = True
        self.breathing_phase = "inhale"
        self.phase_start = time.time()
        self.phase_duration = {"inhale": 4.0, "exhale": 4.0, "hold": 6.0}  # seconds for demo
        self.guide_label.config(text="Breathing: Inhale → Exhale → Hold (repeat). Click 'Start Breath-hold Test' when ready.")
        self._animate()

    def _animate(self):
        # animate lungs: simple scaling between inhale and exhale
        if not self.animating:
            return

        now = time.time()
        elapsed = now - self.phase_start
        phase = self.breathing_phase
        dur = self.phase_duration.get(phase, 4.0)

        t = min(1.0, elapsed / dur)

        # easing: smooth step
        t_smooth = t * t * (3 - 2 * t)

        # size mapping per phase
        if phase == "inhale":
            scale = 1.0 + 0.35 * t_smooth  # expand
        elif phase == "exhale":
            scale = 1.35 - 0.35 * t_smooth  # contract to base
        elif phase == "hold":
            scale = 1.0 + 0.35  # hold expanded state
        else:
            scale = 1.0

        # redraw lungs with scale relative to center
        self._redraw_lungs(scale)

        if t >= 1.0:
            # move to next phase
            if phase == "inhale":
                self.breathing_phase = "hold"
                self.phase_start = time.time()
            elif phase == "hold":
                self.breathing_phase = "exhale"
                self.phase_start = time.time()
            elif phase == "exhale":
                self.breathing_phase = "inhale"
                self.phase_start = time.time()

        # schedule next frame (30 FPS)
        self.animation_after_id = self.root.after(33, self._animate)

    def _redraw_lungs(self, scale):
        # scale relative to the middle of each lung bounding box
        def scale_coords(coords, scale):
            x1, y1, x2, y2 = coords
            cx = (x1 + x2) / 2
            cy = (y1 + y2) / 2
            hw = (x2 - x1) / 2 * scale
            hh = (y2 - y1) / 2 * scale
            return (cx - hw, cy - hh, cx + hw, cy + hh)

        left = scale_coords(self.left_lung_coords, scale)
        right = scale_coords(self.right_lung_coords, scale)

        self.canvas.coords(self.left_lung, *left)
        self.canvas.coords(self.right_lung, *right)

    def stop_breathing_cycle(self):
        if not self.animating:
            return
        self.animating = False
        if self.animation_after_id:
            self.root.after_cancel(self.animation_after_id)
            self.animation_after_id = None
        self.breathing_phase = "idle"
        self._redraw_lungs(1.0)
        self.guide_label.config(text="Breathing cycle stopped. You can run a breath-hold test.")

    # -------------------------
    # Breath-hold test logic
    # -------------------------
    def prepare_start_test(self):
        # optionally stop breathing animation and instruct user
        if self.animating:
            # stop the cyclical animation but leave lungs in normal state
            self.stop_breathing_cycle()
        self.guide_label.config(text="Press 'Start Breath-hold Test' again to begin. Hold your breath after inhaling fully.")
        # reuse same button as start once user confirms
        self.start_test_btn.config(text="Start Breath-hold Test", command=self.start_test_thread)

    def start_test_thread(self):
        # Start test in a new thread to avoid blocking tkinter mainloop during waits
        t = threading.Thread(target=self._start_test, daemon=True)
        t.start()

    def _start_test(self):
        # Quick countdown to let user inhale fully
        self.guide_label.config(text="Get ready: inhale fully now. Test begins in 3...")
        for i in range(3, 0, -1):
            self.guide_label.config(text=f"Get ready: inhale fully now. Test begins in {i}...")
            time.sleep(1)
        # Start the breath-hold test
        self.root.after(0, self._begin_test_ui)

    def _begin_test_ui(self):
        self.test_running = True
        self.test_start_time = time.time()
        self.stop_btn.config(state="normal")
        self.start_test_btn.config(state="disabled")
        self.guide_label.config(text="Test running: Hold your breath now. Press 'Stop (End Test)' or Space when you must breathe.")
        # start timer updates
        self._update_test_timer()

    def _update_test_timer(self):
        if not self.test_running:
            return
        elapsed = time.time() - self.test_start_time
        self.timer_var.set(f"Timer: {elapsed:.2f} s")
        # update lungs to show 'hold' (slightly expanded)
        self._redraw_lungs(1.35)
        # schedule next update
        self.test_timer_update_id = self.root.after(50, self._update_test_timer)

    def stop_test(self):
        if not self.test_running:
            return
        self.test_running = False
        # cancel timer updates if any
        if self.test_timer_update_id:
            self.root.after_cancel(self.test_timer_update_id)
            self.test_timer_update_id = None
        duration = time.time() - self.test_start_time
        self.timer_var.set(f"Timer: {duration:.2f} s")
        self.guide_label.config(text="Test stopped. You breathed — hope you're OK!")
        self.stop_btn.config(state="disabled")
        self.start_test_btn.config(state="normal")
        self.start_test_btn.config(text="Start Breath-hold Test", command=self.prepare_start_test)

        # Evaluate against predicted range
        age = self.age_var.get()
        res = predict_breath_hold_seconds(age)
        if res:
            median, lo, hi = res
            verdict = self._evaluate_duration(duration, lo, median, hi)
            messagebox.showinfo("Result",
                                f"You held your breath for {duration:.2f} seconds.\n\n"
                                f"Predicted range for age {age}: {lo}–{hi} s (median {median} s).\n\n{verdict}")
        else:
            messagebox.showinfo("Result", f"You held your breath for {duration:.2f} seconds.")

        # reset lungs to normal
        self._redraw_lungs(1.0)

    def _evaluate_duration(self, dur, lo, median, hi):
        if dur < lo:
            return "Below typical range for your age (may indicate low breath-hold capacity)."
        elif dur <= median:
            return "Within the lower-to-average range for your age."
        elif dur <= hi:
            return "Above average for your age — good breath-hold capacity!"
        else:
            return "Well above the predicted range — excellent (or outlier) result!"

    def space_toggle(self, event=None):
        # space key: toggle start/stop test
        if self.test_running:
            self.stop_test()
        else:
            # only start if start_test_btn enabled
            state = str(self.start_test_btn['state'])
            if state != "disabled":
                self.prepare_start_test()
                # start immediately
                self.start_test_thread()

# ----------------------------
# Run app
# ----------------------------
def main():
    root = tk.Tk()
    style = ttk.Style(root)
    # Use default theme; keep appearance simple
    app = BreathApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()

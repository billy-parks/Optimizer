import os
import threading
import time
import psutil
import customtkinter as ctk
import anthropic

SYSTEM_PROMPT = """You are an expert Windows performance optimization advisor. Your role is to analyze real-time system metrics and provide clear, actionable recommendations to improve computer performance.

When given system metrics, you will:
1. Identify the most critical bottlenecks (CPU, RAM, disk, or network)
2. Explain what is likely causing the issue in plain language
3. Provide 3-5 specific, prioritized steps the user can take right now to improve performance
4. Flag any processes that are unusually resource-hungry and suggest whether to close them
5. Give a brief overall health assessment (Good / Fair / Poor) at the top

Keep recommendations concise, practical, and safe. Do not recommend anything that could damage the system. Format with clear headers and bullet points."""


class PerformanceOptimizer:
    def __init__(self):
        self.client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        self.metrics = {}
        self.prev_net_io = None
        self.prev_net_time = None
        self.monitoring = True
        self.analyzing = False

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.root = ctk.CTk()
        self.root.title("Performance Optimizer")
        self.root.geometry("1100x700")
        self.root.minsize(900, 600)

        self._build_ui()
        self._prime_psutil()
        self._start_monitoring()

    def _prime_psutil(self):
        psutil.cpu_percent(interval=None)
        self.prev_net_io = psutil.net_io_counters()
        self.prev_net_time = time.time()

    def _build_ui(self):
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=2)
        self.root.grid_rowconfigure(0, weight=1)

        # --- Left panel: metrics ---
        left = ctk.CTkFrame(self.root, corner_radius=10)
        left.grid(row=0, column=0, padx=(12, 6), pady=12, sticky="nsew")
        left.grid_rowconfigure(5, weight=1)
        left.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(left, text="System Metrics", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, pady=(14, 8), padx=14, sticky="w"
        )

        self.cpu_bar, self.cpu_label = self._make_metric_row(left, "CPU Usage", 1)
        self.ram_bar, self.ram_label = self._make_metric_row(left, "Memory Usage", 2)
        self.disk_bar, self.disk_label = self._make_metric_row(left, "Disk Usage", 3)

        net_frame = ctk.CTkFrame(left, fg_color="transparent")
        net_frame.grid(row=4, column=0, padx=14, pady=(4, 8), sticky="ew")
        net_frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(net_frame, text="Network I/O", font=ctk.CTkFont(size=12)).grid(
            row=0, column=0, sticky="w"
        )
        self.net_label = ctk.CTkLabel(net_frame, text="-- KB/s ↑  -- KB/s ↓", font=ctk.CTkFont(size=12))
        self.net_label.grid(row=0, column=1, sticky="e")

        ctk.CTkLabel(left, text="Top Processes", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=5, column=0, padx=14, pady=(4, 2), sticky="w"
        )

        self.proc_frame = ctk.CTkScrollableFrame(left, corner_radius=6)
        self.proc_frame.grid(row=6, column=0, padx=10, pady=(0, 12), sticky="nsew")
        self.proc_frame.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(6, weight=1)

        self.proc_rows = []

        # --- Right panel: AI recommendations ---
        right = ctk.CTkFrame(self.root, corner_radius=10)
        right.grid(row=0, column=1, padx=(6, 12), pady=12, sticky="nsew")
        right.grid_rowconfigure(2, weight=1)
        right.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(right, fg_color="transparent")
        header.grid(row=0, column=0, padx=14, pady=(14, 6), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(header, text="AI Recommendations", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, sticky="w"
        )

        self.analyze_btn = ctk.CTkButton(
            header,
            text="Analyze Now",
            width=130,
            command=self._get_recommendations_threaded,
        )
        self.analyze_btn.grid(row=0, column=1, sticky="e")

        self.status_label = ctk.CTkLabel(right, text="Click 'Analyze Now' to get recommendations.", text_color="gray")
        self.status_label.grid(row=1, column=0, padx=14, pady=(0, 4), sticky="w")

        self.rec_box = ctk.CTkTextbox(right, wrap="word", font=ctk.CTkFont(size=13), corner_radius=6)
        self.rec_box.grid(row=2, column=0, padx=10, pady=(0, 12), sticky="nsew")
        self.rec_box.configure(state="disabled")

    def _make_metric_row(self, parent, label_text, row):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, padx=14, pady=(4, 2), sticky="ew")
        frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(frame, text=label_text, width=110, anchor="w", font=ctk.CTkFont(size=12)).grid(
            row=0, column=0, sticky="w"
        )
        bar = ctk.CTkProgressBar(frame, height=14)
        bar.grid(row=0, column=1, padx=(6, 6), sticky="ew")
        bar.set(0)

        pct_label = ctk.CTkLabel(frame, text="0%", width=40, anchor="e", font=ctk.CTkFont(size=12))
        pct_label.grid(row=0, column=2, sticky="e")

        return bar, pct_label

    def _start_monitoring(self):
        t = threading.Thread(target=self._monitor_loop, daemon=True)
        t.start()

    def _monitor_loop(self):
        while self.monitoring:
            self._update_metrics()
            self.root.after(0, self._refresh_ui)
            time.sleep(2)

    def _update_metrics(self):
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        now = time.time()
        net_io = psutil.net_io_counters()
        if self.prev_net_io and self.prev_net_time:
            elapsed = now - self.prev_net_time
            sent_speed = (net_io.bytes_sent - self.prev_net_io.bytes_sent) / elapsed
            recv_speed = (net_io.bytes_recv - self.prev_net_io.bytes_recv) / elapsed
        else:
            sent_speed = recv_speed = 0
        self.prev_net_io = net_io
        self.prev_net_time = now

        procs = []
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
            try:
                procs.append(p.info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        procs.sort(key=lambda x: (x.get("cpu_percent") or 0) + (x.get("memory_percent") or 0), reverse=True)

        self.metrics = {
            "cpu_pct": cpu,
            "ram_pct": ram.percent,
            "ram_used_gb": ram.used / 1e9,
            "ram_total_gb": ram.total / 1e9,
            "disk_pct": disk.percent,
            "disk_used_gb": disk.used / 1e9,
            "disk_total_gb": disk.total / 1e9,
            "net_sent_kb": sent_speed / 1024,
            "net_recv_kb": recv_speed / 1024,
            "top_procs": procs[:10],
        }

    def _refresh_ui(self):
        m = self.metrics
        if not m:
            return

        self.cpu_bar.set(m["cpu_pct"] / 100)
        self.cpu_label.configure(text=f"{m['cpu_pct']:.0f}%")

        self.ram_bar.set(m["ram_pct"] / 100)
        self.ram_label.configure(text=f"{m['ram_pct']:.0f}%")

        self.disk_bar.set(m["disk_pct"] / 100)
        self.disk_label.configure(text=f"{m['disk_pct']:.0f}%")

        self.net_label.configure(
            text=f"{m['net_sent_kb']:.1f} KB/s ↑  {m['net_recv_kb']:.1f} KB/s ↓"
        )

        for widget in self.proc_frame.winfo_children():
            widget.destroy()

        headers = ("Process", "CPU %", "RAM %")
        for col, h in enumerate(headers):
            ctk.CTkLabel(
                self.proc_frame,
                text=h,
                font=ctk.CTkFont(size=11, weight="bold"),
                anchor="w" if col == 0 else "e",
            ).grid(row=0, column=col, padx=(4, 4), pady=(2, 0), sticky="ew")
        self.proc_frame.grid_columnconfigure(0, weight=1)

        for i, p in enumerate(m["top_procs"], start=1):
            name = (p.get("name") or "?")[:28]
            cpu = f"{p.get('cpu_percent') or 0:.1f}"
            ram = f"{p.get('memory_percent') or 0:.1f}"
            row_bg = ("gray20", "gray17")[i % 2]
            for col, val in enumerate((name, cpu, ram)):
                ctk.CTkLabel(
                    self.proc_frame,
                    text=val,
                    font=ctk.CTkFont(size=11),
                    anchor="w" if col == 0 else "e",
                    fg_color=row_bg,
                    corner_radius=3,
                ).grid(row=i, column=col, padx=(4, 4), pady=1, sticky="ew")

    def _get_recommendations_threaded(self):
        if self.analyzing:
            return
        self.analyzing = True
        self.analyze_btn.configure(state="disabled", text="Analyzing...")
        t = threading.Thread(target=self._get_recommendations, daemon=True)
        t.start()

    def _get_recommendations(self):
        if not self.metrics:
            self.root.after(0, self._show_error, "No metrics collected yet. Please wait a moment.")
            return

        m = self.metrics
        procs_text = "\n".join(
            f"  - {p.get('name', '?')} (PID {p.get('pid', '?')}): CPU {p.get('cpu_percent', 0):.1f}%, RAM {p.get('memory_percent', 0):.1f}%"
            for p in m["top_procs"]
        )

        user_message = f"""Current system metrics (Windows 11):

CPU Usage: {m['cpu_pct']:.1f}%
Memory Usage: {m['ram_pct']:.1f}% ({m['ram_used_gb']:.2f} GB used of {m['ram_total_gb']:.2f} GB)
Disk Usage: {m['disk_pct']:.1f}% ({m['disk_used_gb']:.1f} GB used of {m['disk_total_gb']:.1f} GB)
Network: {m['net_sent_kb']:.1f} KB/s upload, {m['net_recv_kb']:.1f} KB/s download

Top 10 Processes by resource usage:
{procs_text}

Please analyze these metrics and provide actionable recommendations to improve performance."""

        self.root.after(0, self._start_streaming_response)

        try:
            with self.client.messages.stream(
                model="claude-opus-4-7",
                max_tokens=1024,
                thinking={"type": "adaptive"},
                system=[
                    {
                        "type": "text",
                        "text": SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": user_message}],
            ) as stream:
                for text in stream.text_stream:
                    self.root.after(0, self._append_streaming_text, text)

            self.root.after(0, self._finish_streaming)

        except anthropic.AuthenticationError:
            self.root.after(
                0,
                self._show_error,
                "Authentication failed. Please set the ANTHROPIC_API_KEY environment variable and restart the app.",
            )
        except anthropic.APIConnectionError:
            self.root.after(0, self._show_error, "Could not connect to the Anthropic API. Check your internet connection.")
        except anthropic.RateLimitError:
            self.root.after(0, self._show_error, "Rate limit reached. Please wait a moment and try again.")
        except Exception as e:
            self.root.after(0, self._show_error, f"Error: {e}")

    def _start_streaming_response(self):
        self.rec_box.configure(state="normal")
        self.rec_box.delete("1.0", "end")
        self.rec_box.configure(state="disabled")
        self.status_label.configure(text="Generating recommendations...", text_color="gray")

    def _append_streaming_text(self, text):
        self.rec_box.configure(state="normal")
        self.rec_box.insert("end", text)
        self.rec_box.see("end")
        self.rec_box.configure(state="disabled")

    def _finish_streaming(self):
        ts = time.strftime("%H:%M:%S")
        self.status_label.configure(text=f"Last analyzed at {ts}", text_color="gray")
        self.analyze_btn.configure(state="normal", text="Analyze Now")
        self.analyzing = False

    def _show_error(self, message):
        self.rec_box.configure(state="normal")
        self.rec_box.delete("1.0", "end")
        self.rec_box.insert("end", f"Error: {message}")
        self.rec_box.configure(state="disabled")
        self.status_label.configure(text="Analysis failed.", text_color="red")
        self.analyze_btn.configure(state="normal", text="Analyze Now")
        self.analyzing = False

    def run(self):
        self.root.mainloop()
        self.monitoring = False


if __name__ == "__main__":
    app = PerformanceOptimizer()
    app.run()

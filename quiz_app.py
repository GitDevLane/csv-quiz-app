"""
Tkinter CSV Quiz App (MC + True/False)

CSV header (required):
type,question,correct,wrong1,wrong2,wrong3

Example:
mc,What port does HTTPS use?,443,80,22,53
tf,TCP is connection-oriented.,True,,,

How it works:
- Load CSV on the Load page
- Start Quiz
- Answer questions (radio buttons)
- Results page shows score + wrong answers list
- Optional: Retry missed questions

Run:
python quiz_app.py
"""

from __future__ import annotations

import csv
import random
import tkinter as tk
from dataclasses import dataclass
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional, Tuple


# ----------------------------
# CSV LOADER
# ----------------------------

REQUIRED_HEADERS = ["type", "question", "correct", "wrong1", "wrong2", "wrong3"]


def _clean(s: Optional[str]) -> str:
    return (s or "").strip()


def _normalize_tf(value: str) -> Optional[str]:
    v = _clean(value).lower()
    if v in {"true", "t", "1", "yes", "y"}:
        return "True"
    if v in {"false", "f", "0", "no", "n"}:
        return "False"
    return None


def load_questions(csv_path: str, *, shuffle_choices_for_tf: bool = False) -> Tuple[List[Dict], List[str]]:
    questions: List[Dict] = []
    errors: List[str] = []

    try:
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)

            if reader.fieldnames is None:
                return [], ["CSV appears to be missing a header row."]

            headers = [h.strip() for h in reader.fieldnames if h is not None]
            missing = [h for h in REQUIRED_HEADERS if h not in headers]
            if missing:
                return [], [f"Missing required header(s): {', '.join(missing)}. Expected: {', '.join(REQUIRED_HEADERS)}"]

            for line_no, row in enumerate(reader, start=2):
                qtype = _clean(row.get("type")).lower()
                qtext = _clean(row.get("question"))
                correct = _clean(row.get("correct"))
                wrong1 = _clean(row.get("wrong1"))
                wrong2 = _clean(row.get("wrong2"))
                wrong3 = _clean(row.get("wrong3"))

                if qtype not in {"mc", "tf"}:
                    errors.append(f"Line {line_no}: invalid type '{qtype}'. Use 'mc' or 'tf'. Skipped.")
                    continue
                if not qtext:
                    errors.append(f"Line {line_no}: missing question text. Skipped.")
                    continue
                if not correct:
                    errors.append(f"Line {line_no}: missing correct answer. Skipped.")
                    continue

                if qtype == "tf":
                    norm = _normalize_tf(correct)
                    if norm is None:
                        errors.append(
                            f"Line {line_no}: tf correct must be True/False (accepted: True/False, T/F, 1/0, yes/no). Skipped."
                        )
                        continue
                    choices = ["True", "False"]
                    if shuffle_choices_for_tf:
                        random.shuffle(choices)
                    questions.append({
                        "type": "tf",
                        "question": qtext,
                        "choices": choices,
                        "correct": norm
                    })
                else:
                    # mc
                    if not (wrong1 and wrong2 and wrong3):
                        errors.append(f"Line {line_no}: mc requires wrong1, wrong2, wrong3. Skipped.")
                        continue
                    raw_choices = [correct, wrong1, wrong2, wrong3]
                    cleaned = [c.strip() for c in raw_choices]
                    lower = [c.lower() for c in cleaned]
                    if len(set(lower)) != 4:
                        errors.append(f"Line {line_no}: mc choices must be 4 distinct items. Skipped.")
                        continue
                    choices = cleaned[:]
                    random.shuffle(choices)
                    questions.append({
                        "type": "mc",
                        "question": qtext,
                        "choices": choices,
                        "correct": correct.strip()
                    })

    except FileNotFoundError:
        return [], [f"File not found: {csv_path}"]
    except PermissionError:
        return [], [f"Permission denied: {csv_path} (file may be open in another program)"]
    except UnicodeDecodeError:
        return [], [f"Could not read file encoding. Try saving as UTF-8: {csv_path}"]
    except csv.Error as e:
        return [], [f"CSV parsing error: {e}"]
    except Exception as e:
        return [], [f"Unexpected error: {type(e).__name__}: {e}"]

    if not questions:
        errors.append("No valid questions were loaded.")

    return questions, errors


# ----------------------------
# QUIZ STATE
# ----------------------------

@dataclass
class Response:
    question: str
    selected: str
    correct: str

    @property
    def is_correct(self) -> bool:
        return self.selected == self.correct


class QuizSession:
    def __init__(self) -> None:
        self.source_file: Optional[str] = None
        self.questions: List[Dict] = []
        self.quiz_questions: List[Dict] = []
        self.responses: List[Response] = []
        self.index: int = 0

    def load_from_csv(self, path: str) -> List[str]:
        qs, errs = load_questions(path)
        self.source_file = path
        self.questions = qs
        return errs

    def start_quiz(self, *, use_questions: Optional[List[Dict]] = None, limit: Optional[int] = None) -> None:
        base = list(use_questions) if use_questions is not None else list(self.questions)
        random.shuffle(base)
        if limit is not None and limit > 0:
            base = base[:limit]

        self.quiz_questions = base
        self.responses = []
        self.index = 0

    def current(self) -> Optional[Dict]:
        if 0 <= self.index < len(self.quiz_questions):
            return self.quiz_questions[self.index]
        return None

    def answer_current(self, selected: str) -> None:
        q = self.current()
        if q is None:
            return
        self.responses.append(Response(
            question=q["question"],
            selected=selected,
            correct=q["correct"],
        ))
        self.index += 1

    def score(self) -> Tuple[int, int]:
        total = len(self.responses)
        correct = sum(1 for r in self.responses if r.is_correct)
        return correct, total

    def wrong_responses(self) -> List[Response]:
        return [r for r in self.responses if not r.is_correct]

    def wrong_questions_as_dicts(self) -> List[Dict]:
        wrong_set = {r.question for r in self.wrong_responses()}
        return [q for q in self.quiz_questions if q["question"] in wrong_set]


# ----------------------------
# TKINTER APP + PAGES
# ----------------------------

class QuizApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("CSV Quiz App")
        self.geometry("900x600")
        self.minsize(780, 520)

        self.session = QuizSession()

        container = ttk.Frame(self, padding=12)
        container.pack(fill="both", expand=True)

        self.pages: Dict[str, ttk.Frame] = {}
        for PageCls in (LoadPage, QuizPage, ResultsPage):
            page = PageCls(container, self)
            self.pages[PageCls.__name__] = page
            page.grid(row=0, column=0, sticky="nsew")

        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        self.show("LoadPage")

    def show(self, page_name: str) -> None:
        page = self.pages[page_name]
        page.tkraise()
        # Optional hook when a page becomes visible
        if hasattr(page, "on_show"):
            page.on_show()


class LoadPage(ttk.Frame):
    def __init__(self, parent: ttk.Frame, app: QuizApp) -> None:
        super().__init__(parent)
        self.app = app

        title = ttk.Label(self, text="Load Quiz CSV", font=("Segoe UI", 18, "bold"))
        title.pack(anchor="w", pady=(0, 10))

        info_frame = ttk.Frame(self)
        info_frame.pack(fill="x", pady=(0, 10))

        self.file_label = ttk.Label(info_frame, text="No file loaded.")
        self.file_label.pack(anchor="w")

        self.count_label = ttk.Label(info_frame, text="Questions loaded: 0")
        self.count_label.pack(anchor="w")

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x", pady=(10, 10))

        ttk.Button(btn_frame, text="Choose CSV...", command=self.choose_csv).pack(side="left")
        ttk.Button(btn_frame, text="Start Quiz", command=self.start_quiz).pack(side="left", padx=8)

        options = ttk.Labelframe(self, text="Options", padding=10)
        options.pack(fill="x", pady=(10, 10))

        self.limit_var = tk.StringVar(value="0")
        ttk.Label(options, text="Number of questions (0 = all):").grid(row=0, column=0, sticky="w")
        self.limit_entry = ttk.Entry(options, textvariable=self.limit_var, width=10)
        self.limit_entry.grid(row=0, column=1, sticky="w", padx=8)

        options.columnconfigure(2, weight=1)

        # A simple help box
        help_box = ttk.Labelframe(self, text="CSV Format", padding=10)
        help_box.pack(fill="both", expand=True, pady=(10, 0))

        format_text = (
            "Header required:\n"
            "  type,question,correct,wrong1,wrong2,wrong3\n\n"
            "Examples:\n"
            "  mc,What port does HTTPS use?,443,80,22,53\n"
            "  tf,TCP is connection-oriented.,True,,,\n\n"
            "Notes:\n"
            "- 'mc' requires correct + wrong1..wrong3\n"
            "- 'tf' uses choices True/False (correct can be True/False, T/F, 1/0, yes/no)"
        )
        self.format_label = ttk.Label(help_box, text=format_text, justify="left")
        self.format_label.pack(anchor="w")

    def on_show(self) -> None:
        # Refresh labels when returning to this page
        s = self.app.session
        if s.source_file:
            self.file_label.config(text=f"Loaded file: {s.source_file}")
        else:
            self.file_label.config(text="No file loaded.")
        self.count_label.config(text=f"Questions loaded: {len(s.questions)}")

    def choose_csv(self) -> None:
        path = filedialog.askopenfilename(
            title="Select quiz CSV",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if not path:
            return

        errs = self.app.session.load_from_csv(path)

        # Update labels
        self.file_label.config(text=f"Loaded file: {path}")
        self.count_label.config(text=f"Questions loaded: {len(self.app.session.questions)}")

        if errs:
            # Show first few to avoid a giant popup
            preview = "\n".join(f"- {e}" for e in errs[:8])
            extra = "" if len(errs) <= 8 else f"\n... plus {len(errs)-8} more."
            messagebox.showwarning("CSV Load Warnings", f"Loaded with warnings:\n\n{preview}{extra}")

        if len(self.app.session.questions) == 0:
            messagebox.showerror("No Questions", "No valid questions were loaded. Check the CSV format.")

    def start_quiz(self) -> None:
        s = self.app.session
        if not s.questions:
            messagebox.showinfo("Load a CSV first", "Please choose a CSV file with questions first.")
            return

        # Parse limit
        try:
            limit = int(_clean(self.limit_var.get()) or "0")
        except ValueError:
            messagebox.showerror("Invalid number", "Number of questions must be an integer (0 = all).")
            return
        if limit < 0:
            messagebox.showerror("Invalid number", "Number of questions can’t be negative.")
            return

        s.start_quiz(limit=None if limit == 0 else limit)
        self.app.show("QuizPage")


class QuizPage(ttk.Frame):
    def __init__(self, parent: ttk.Frame, app: QuizApp) -> None:
        super().__init__(parent)
        self.app = app

        top = ttk.Frame(self)
        top.pack(fill="x")

        self.progress_label = ttk.Label(top, text="Question 0 of 0", font=("Segoe UI", 12, "bold"))
        self.progress_label.pack(side="left", anchor="w")

        ttk.Button(top, text="Quit Quiz", command=self.quit_quiz).pack(side="right")

        ttk.Separator(self).pack(fill="x", pady=10)

        self.question_label = ttk.Label(self, text="", font=("Segoe UI", 14), wraplength=820, justify="left")
        self.question_label.pack(anchor="w", pady=(0, 12))

        self.choice_var = tk.StringVar(value="")
        self.choice_frame = ttk.Frame(self)
        self.choice_frame.pack(fill="x", anchor="w")

        nav = ttk.Frame(self)
        nav.pack(fill="x", pady=16)

        self.next_btn = ttk.Button(nav, text="Next", command=self.on_next)
        self.next_btn.pack(side="right")

        self.feedback_label = ttk.Label(nav, text="", foreground="red")
        self.feedback_label.pack(side="left", anchor="w")

        # Keep references to current radio widgets so we can destroy/rebuild
        self._radio_buttons: List[ttk.Radiobutton] = []

    def on_show(self) -> None:
        self.render_current()

    def quit_quiz(self) -> None:
        if messagebox.askyesno("Quit Quiz", "Quit this quiz and return to the Load page?"):
            self.app.show("LoadPage")

    def render_current(self) -> None:
        s = self.app.session
        q = s.current()
        total = len(s.quiz_questions)

        if q is None:
            # Finished
            self.app.show("ResultsPage")
            return

        self.feedback_label.config(text="")
        self.choice_var.set("")

        self.progress_label.config(text=f"Question {s.index + 1} of {total}")
        self.question_label.config(text=q["question"])

        # Clear old radios
        for rb in self._radio_buttons:
            rb.destroy()
        self._radio_buttons.clear()

        # Build radios for choices
        for i, choice in enumerate(q["choices"]):
            rb = ttk.Radiobutton(
                self.choice_frame,
                text=choice,
                value=choice,
                variable=self.choice_var
            )
            rb.pack(anchor="w", pady=4)
            self._radio_buttons.append(rb)

        # Change button text on last question
        if s.index == total - 1:
            self.next_btn.config(text="Finish")
        else:
            self.next_btn.config(text="Next")

    def on_next(self) -> None:
        selected = self.choice_var.get()
        if not selected:
            self.feedback_label.config(text="Please select an answer before continuing.")
            return

        self.app.session.answer_current(selected)
        self.render_current()


class ResultsPage(ttk.Frame):
    def __init__(self, parent: ttk.Frame, app: QuizApp) -> None:
        super().__init__(parent)
        self.app = app

        title = ttk.Label(self, text="Results", font=("Segoe UI", 18, "bold"))
        title.pack(anchor="w", pady=(0, 10))

        self.score_label = ttk.Label(self, text="", font=("Segoe UI", 12))
        self.score_label.pack(anchor="w")

        btns = ttk.Frame(self)
        btns.pack(fill="x", pady=10)

        ttk.Button(btns, text="New Quiz (shuffle)", command=self.new_quiz).pack(side="left")
        ttk.Button(btns, text="Retry Missed Only", command=self.retry_missed).pack(side="left", padx=8)
        ttk.Button(btns, text="Back to Load Page", command=lambda: self.app.show("LoadPage")).pack(side="right")

        ttk.Separator(self).pack(fill="x", pady=10)

        wrong_box = ttk.LabelFrame(self, text="Missed Questions", padding=8)
        wrong_box.pack(fill="both", expand=True)

        columns = ("question", "your_answer", "correct_answer")
        self.tree = ttk.Treeview(wrong_box, columns=columns, show="headings")
        self.tree.heading("question", text="Question")
        self.tree.heading("your_answer", text="Your Answer")
        self.tree.heading("correct_answer", text="Correct Answer")

        # Column widths (user can resize)
        self.tree.column("question", width=520, anchor="w")
        self.tree.column("your_answer", width=160, anchor="w")
        self.tree.column("correct_answer", width=160, anchor="w")

        vsb = ttk.Scrollbar(wrong_box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.empty_label = ttk.Label(self, text="", font=("Segoe UI", 11))
        self.empty_label.pack(anchor="w", pady=(10, 0))

    def on_show(self) -> None:
        s = self.app.session
        correct, total = s.score()
        pct = (correct / total * 100.0) if total else 0.0
        self.score_label.config(text=f"Score: {correct}/{total} ({pct:.1f}%)")

        # Clear table
        for item in self.tree.get_children():
            self.tree.delete(item)

        wrong = s.wrong_responses()
        if not wrong:
            self.empty_label.config(text="Nice — you didn’t miss any questions.")
        else:
            self.empty_label.config(text=f"Missed: {len(wrong)}")
            for r in wrong:
                self.tree.insert("", "end", values=(r.question, r.selected, r.correct))

    def new_quiz(self) -> None:
        s = self.app.session
        if not s.questions:
            self.app.show("LoadPage")
            return
        s.start_quiz()
        self.app.show("QuizPage")

    def retry_missed(self) -> None:
        s = self.app.session
        wrong_qs = s.wrong_questions_as_dicts()
        if not wrong_qs:
            messagebox.showinfo("No missed questions", "You didn’t miss any questions to retry.")
            return
        s.start_quiz(use_questions=wrong_qs)
        self.app.show("QuizPage")


def main() -> None:
    app = QuizApp()
    app.mainloop()


if __name__ == "__main__":
    main()
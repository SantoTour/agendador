import tkinter as tk
from tkinter import messagebox
from tkinter import ttk, messagebox
from datetime import datetime
import subprocess
import ctypes
import sys

PREFIX = "AgendadorEnergia_"

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False

def run_powershell(script):
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "Erro ao executar o comando.").strip())
    return result.stdout.strip()

def ps_quote(value):
    return "'" + value.replace("'", "''") + "'"

def schedule_action(action, when):
    # The main task runs as SYSTEM. Reminder tasks run in the interactive user
    # session so Windows can display notices and the cancellable countdown.
    stamp = when.strftime("%Y%m%d_%H%M%S")
    task_name = PREFIX + stamp + "_" + action.upper()
    exe_path = sys.executable
    # In a PyInstaller build sys.executable is the packaged application.
    # During source execution it is python.exe; build.bat produces the EXE.
    main_args = "/s /f /t 0" if action == "DESLIGAR" else "/r /f /t 0"

    main_script = f"""
$action = New-ScheduledTaskAction -Execute {ps_quote(r'$env:WINDIR\\System32\\shutdown.exe')} -Argument {ps_quote(main_args)}
$trigger = New-ScheduledTaskTrigger -Once -At ([datetime]::ParseExact({ps_quote(when.strftime('%Y-%m-%d %H:%M:%S'))}, 'yyyy-MM-dd HH:mm:ss', $null))
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName {ps_quote(task_name)} -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Agendador de Energia - execução forçada' -Force | Out-Null
"""

    # Reminder tasks are created for -60, -30 and -120 seconds.
    # They run only while the scheduling user has an interactive session.
    reminders = [
        (60, "AVISO", "Faltam 60 minutos para a execução agendada."),
        (30, "AVISO", "Faltam 30 minutos para a execução agendada."),
        (2, "COUNTDOWN", "")
    ]
    for minutes, kind, message in reminders:
        offset = minutes * 60
        reminder_time = when.timestamp() - offset
        reminder_dt = datetime.fromtimestamp(reminder_time)
        if reminder_dt <= datetime.now():
            continue
        reminder_name = task_name + "_" + kind + "_" + str(minutes)
        if kind == "AVISO":
            ps_message = message + (" O computador será desligado." if action == "DESLIGAR" else " O computador será reiniciado.")
            command = (
                "Add-Type -AssemblyName PresentationFramework; "
                f"[System.Windows.MessageBox]::Show({ps_quote(ps_message)}, "
                "'Agendador de Energia', 'OK', 'Information') | Out-Null"
            )
            reminder_action = f"New-ScheduledTaskAction -Execute 'powershell.exe' -Argument {ps_quote('-NoProfile -WindowStyle Hidden -Command ' + command)}"
        else:
            # Launch the app's own visible 120-second countdown window.
            reminder_action = f"New-ScheduledTaskAction -Execute {ps_quote(exe_path)} -Argument {ps_quote('--countdown ' + task_name + ' ' + action)}"

        reminder_script = f"""
$ra = {reminder_action}
$rt = New-ScheduledTaskTrigger -Once -At ([datetime]::ParseExact({ps_quote(reminder_dt.strftime('%Y-%m-%d %H:%M:%S'))}, 'yyyy-MM-dd HH:mm:ss', $null))
$rp = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$rs = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName {ps_quote(reminder_name)} -Action $ra -Trigger $rt -Principal $rp -Settings $rs -Description 'Aviso do Agendador de Energia' -Force | Out-Null
"""
        run_powershell(reminder_script)

    run_powershell(main_script)
    return task_name

def list_tasks():
    script = f"""
$items = Get-ScheduledTask -TaskName {ps_quote(PREFIX + '*')} -ErrorAction SilentlyContinue | Where-Object {{ $_.TaskName -notmatch '_(AVISO|COUNTDOWN)_' }}
foreach ($item in $items) {{
  $info = Get-ScheduledTaskInfo -TaskName $item.TaskName -ErrorAction SilentlyContinue
  [pscustomobject]@{{Name=$item.TaskName; State=[string]$item.State; NextRun=if($info){{$info.NextRunTime.ToString('dd/MM/yyyy HH:mm')}}else{{''}}; Action=($item.Actions | ForEach-Object {{$_.Arguments}}) -join ' '}}
}} | ConvertTo-Json -Compress
"""
    out = run_powershell(script)
    if not out:
        return []
    import json
    data = json.loads(out)
    return data if isinstance(data, list) else [data]

def cancel_task(name):
    if not name.startswith(PREFIX):
        raise ValueError("Tarefa não reconhecida.")
    run_powershell(f"Get-ScheduledTask -TaskName {ps_quote(name + '*')} -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false")


def run_countdown(task_name, action):
    """Visible 120-second countdown. Cancel removes this app's scheduled tasks."""
    root = tk.Tk()
    root.title("Agendador de Energia — execução iminente")
    root.geometry("430x270")
    root.resizable(False, False)
    root.configure(bg="#101827")
    root.attributes("-topmost", True)

    title = "Desligamento em" if action == "DESLIGAR" else "Reinicialização em"
    tk.Label(root, text=title, bg="#101827", fg="#F8FAFC",
             font=("Segoe UI", 16, "bold")).pack(pady=(24, 8))
    counter = tk.Label(root, text="02:00", bg="#101827", fg="#65D6A0",
                       font=("Consolas", 42, "bold"))
    counter.pack(pady=4)
    tk.Label(root, text="Salve seus arquivos. A execução será forçada e\nprogramas abertos poderão ser encerrados sem salvar.",
             bg="#101827", fg="#CBD5E1", justify="center").pack(pady=8)

    state = {"remaining": 120, "cancelled": False}

    def cancel():
        if messagebox.askyesno("Cancelar execução", "Deseja cancelar este desligamento/reinício agendado?"):
            try:
                cancel_task(task_name)
                state["cancelled"] = True
                root.destroy()
            except Exception as e:
                messagebox.showerror("Não foi possível cancelar", str(e))

    tk.Button(root, text="CANCELAR AGENDAMENTO", command=cancel,
              bg="#B45309", fg="white", activebackground="#92400E",
              relief="flat", font=("Segoe UI", 11, "bold"), padx=18, pady=10).pack(pady=(8, 16))

    def tick():
        if state["cancelled"] or not root.winfo_exists():
            return
        remaining = state["remaining"]
        counter.config(text=f"{remaining // 60:02d}:{remaining % 60:02d}")
        if remaining <= 0:
            root.destroy()
            return
        state["remaining"] -= 1
        root.after(1000, tick)

    tick()
    root.mainloop()

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Agendador de Energia")
        self.geometry("540x520")
        self.minsize(500, 480)
        self.configure(bg="#101827")
        self.option_add("*Font", ("Segoe UI", 10))
        self._build()
        self.refresh()

    def _build(self):
        outer = tk.Frame(self, bg="#101827", padx=24, pady=20)
        outer.pack(fill="both", expand=True)
        tk.Label(outer, text="AGENDADOR DE ENERGIA", bg="#101827", fg="#F8FAFC",
                 font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(outer, text="Programe o desligamento ou a reinicialização do Windows.",
                 bg="#101827", fg="#AAB7C8").pack(anchor="w", pady=(3, 18))

        panel = tk.Frame(outer, bg="#1D293B", padx=18, pady=16)
        panel.pack(fill="x")
        tk.Label(panel, text="O que deseja fazer?", bg="#1D293B", fg="#F8FAFC",
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.action = tk.StringVar(value="DESLIGAR")
        rb = tk.Frame(panel, bg="#1D293B")
        rb.pack(anchor="w", pady=(8, 14))
        tk.Radiobutton(rb, text="Desligar PC", variable=self.action, value="DESLIGAR",
                       bg="#1D293B", fg="#F8FAFC", selectcolor="#26364D",
                       activebackground="#1D293B", activeforeground="#FFFFFF").pack(side="left", padx=(0, 22))
        tk.Radiobutton(rb, text="Reiniciar PC", variable=self.action, value="REINICIAR",
                       bg="#1D293B", fg="#F8FAFC", selectcolor="#26364D",
                       activebackground="#1D293B", activeforeground="#FFFFFF").pack(side="left")

        fields = tk.Frame(panel, bg="#1D293B")
        fields.pack(fill="x")
        tk.Label(fields, text="Data (DD/MM/AAAA)", bg="#1D293B", fg="#CBD5E1").grid(row=0, column=0, sticky="w")
        tk.Label(fields, text="Hora (HH:MM)", bg="#1D293B", fg="#CBD5E1").grid(row=0, column=1, sticky="w", padx=(14,0))
        now = datetime.now()
        self.date_var = tk.StringVar(value=now.strftime("%d/%m/%Y"))
        self.time_var = tk.StringVar(value=now.strftime("%H:%M"))
        tk.Entry(fields, textvariable=self.date_var, width=18, font=("Segoe UI", 12)).grid(row=1, column=0, sticky="ew", pady=(5,0))
        tk.Entry(fields, textvariable=self.time_var, width=10, font=("Segoe UI", 12)).grid(row=1, column=1, sticky="ew", padx=(14,0), pady=(5,0))
        fields.columnconfigure(0, weight=1)
        tk.Button(panel, text="AGENDAR", command=self.schedule, bg="#16A36A", fg="white",
                  activebackground="#128454", activeforeground="white", relief="flat",
                  font=("Segoe UI", 11, "bold"), padx=18, pady=10).pack(fill="x", pady=(18, 0))

        tk.Label(outer, text="AGENDAMENTOS CRIADOS", bg="#101827", fg="#F8FAFC",
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(20, 8))
        list_frame = tk.Frame(outer, bg="#1D293B", padx=8, pady=8)
        list_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(list_frame, bg="#111C2D", fg="#E5EDF7",
                                  selectbackground="#2563EB", relief="flat",
                                  font=("Segoe UI", 9), height=7)
        self.listbox.pack(fill="both", expand=True)
        buttons = tk.Frame(list_frame, bg="#1D293B")
        buttons.pack(fill="x", pady=(8,0))
        tk.Button(buttons, text="Atualizar", command=self.refresh, relief="flat",
                  bg="#334155", fg="white", padx=12, pady=6).pack(side="left")
        tk.Button(buttons, text="Cancelar selecionado", command=self.cancel_selected,
                  relief="flat", bg="#B45309", fg="white", padx=12, pady=6).pack(side="right")
        tk.Label(outer, text="Os agendamentos ficam no Windows e continuam ativos após fechar este app.",
                 bg="#101827", fg="#94A3B8", font=("Segoe UI", 8), wraplength=480).pack(anchor="w", pady=(10,0))
        self.tasks = []

    def schedule(self):
        try:
            when = datetime.strptime(self.date_var.get().strip() + " " + self.time_var.get().strip(), "%d/%m/%Y %H:%M")
            if when <= datetime.now():
                messagebox.showwarning("Data inválida", "Escolha uma data e horário futuros.")
                return
            action = self.action.get()
            verb = "desligar" if action == "DESLIGAR" else "reiniciar"
            if not messagebox.askyesno("Confirmar agendamento",
                f"O computador será {verb} em {when.strftime('%d/%m/%Y às %H:%M')}.\n\nDeseja continuar?"):
                return
            name = schedule_action(action, when)
            messagebox.showinfo("Agendamento criado", "Agendamento registrado no Windows com sucesso.")
            self.refresh()
        except Exception as e:
            messagebox.showerror("Não foi possível agendar", str(e))

    def refresh(self):
        self.listbox.delete(0, tk.END)
        try:
            self.tasks = list_tasks()
            for item in self.tasks:
                action = "Reiniciar" if "/r" in (item.get("Action") or "").lower() else "Desligar"
                next_run = item.get("NextRun") or "horário não disponível"
                self.listbox.insert(tk.END, f"{next_run}  |  {action}")
        except Exception as e:
            self.tasks = []
            self.listbox.insert(tk.END, "Não foi possível carregar os agendamentos.")
            messagebox.showerror("Erro", str(e))

    def cancel_selected(self):
        selection = self.listbox.curselection()
        if not selection:
            messagebox.showwarning("Selecione uma tarefa", "Selecione um agendamento na lista.")
            return
        item = self.tasks[selection[0]]
        if messagebox.askyesno("Cancelar agendamento", "Deseja cancelar o agendamento selecionado?"):
            try:
                cancel_task(item["Name"])
                self.refresh()
                messagebox.showinfo("Cancelado", "Agendamento cancelado.")
            except Exception as e:
                messagebox.showerror("Erro ao cancelar", str(e))

if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "--countdown":
        run_countdown(sys.argv[2], sys.argv[3])
        sys.exit(0)
    if not is_admin():
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Permissão necessária", "Execute o aplicativo como administrador.")
        root.destroy()
        sys.exit(1)
    App().mainloop()

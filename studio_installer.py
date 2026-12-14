# -*- coding: utf-8 -*-
"""Aba 3: geração do instalador standalone (.EXE)."""
from studio_common import *  # noqa: F401,F403


class InstallerBuilderMixin:
    # =========================================================================
    # LOCALIZADOR DO INTERPRETADOR PYTHON DO SISTEMA (PARA O STUDIO EM .EXE)
    # =========================================================================
    @staticmethod
    def _python_works(cand):
        """Confere se o candidato é um Python de verdade (o atalho da Microsoft Store em WindowsApps
        existe como arquivo, mas só abre a loja)."""
        if not cand or not os.path.isfile(cand) or "windowsapps" in os.path.normcase(cand):
            return False
        try:
            r = subprocess.run([cand, "-c", "import sys; print(sys.version_info[0])"], capture_output=True,
                               text=True, timeout=20,
                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            return r.returncode == 0 and r.stdout.strip() == "3"
        except Exception:
            return False

    def _get_system_python_executable(self):
        """Python usado para rodar o PyInstaller e a pré-visualização. Devolve None se não houver nenhum.

        Studio compilado (.exe): sys.executable é o PRÓPRIO Studio; antes ele era usado como último recurso e
        "Gerar .EXE"/"Pré-visualizar" abriam outra janela do Studio em vez de gerar o instalador."""
        if not getattr(sys, "frozen", False):
            return sys.executable

        candidates = [shutil.which(n) for n in ("python", "python3", "py")]
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        py_base = os.path.join(local_app_data, "Programs", "Python")
        if os.path.isdir(py_base):
            for folder in sorted(os.listdir(py_base), reverse=True):
                candidates.append(os.path.join(py_base, folder, "python.exe"))
        for cand in candidates:
            if self._python_works(cand):
                return cand
        return None

    def _require_python(self):
        py_exe = self._get_system_python_executable()
        if not py_exe:
            messagebox.showerror(
                "Python Não Encontrado",
                "Para gerar ou pré-visualizar o instalador é preciso ter o Python instalado neste computador.\n\n"
                "Instale o Python (python.org) marcando a opção 'Add python.exe to PATH' e tente de novo."
            )
        return py_exe

    # =========================================================================
    # LÓGICA DA ABA 3: GERADOR DO INSTALADOR (.EXE) + CLEAN WORKSPACE
    # =========================================================================
    def _init_installer_builder_tab(self):
        if not self.inst_payload_path_var.get().strip():
            cands_dat = [
                os.path.join(self.installer_pkg_dir, PAYLOAD_FILENAME),
                os.path.join(self.base_dir, PAYLOAD_FILENAME),
            ]
            found_dat = next((p for p in cands_dat if os.path.isfile(p)), cands_dat[0])
            self.inst_payload_path_var.set(found_dat)

        if not self.inst_sidebar_img_var.get().strip():
            img_names = ["lateral.jpg", "lateral.png", "lateral.jpeg", "bg.jpg", "bg.png", "banner.jpg", "cod4.jpg", "mw.jpg"]
            cands_img = [os.path.join(self.base_dir, n) for n in img_names]
            for fn in sorted(os.listdir(self.base_dir)):
                if fn.lower().endswith((".jpg", ".jpeg", ".png")):
                    cands_img.append(os.path.join(self.base_dir, fn))
            found_img = next((p for p in cands_img if os.path.isfile(p)), "")
            self.inst_sidebar_img_var.set(found_img)

        if not self.inst_ico_path_var.get().strip():
            cands_ico = [
                os.path.join(self.base_dir, "icone.ico"),
                os.path.join(self.base_dir, "mw.ico"),
            ]
            for fn in sorted(os.listdir(self.base_dir)):
                if fn.lower().endswith(".ico"):
                    cands_ico.append(os.path.join(self.base_dir, fn))
            found_ico = next((p for p in cands_ico if os.path.isfile(p)), "")
            self.inst_ico_path_var.set(found_ico)

        self._update_inst_sidebar_preview()

    def _update_inst_sidebar_preview(self):
        self.inst_preview_canvas.delete("all")
        img_p = self.inst_sidebar_img_var.get().strip()
        if img_p and os.path.isfile(img_p) and HAS_PIL:
            try:
                pil_img = Image.open(img_p).convert("RGB")
                resample_filter = getattr(Image, "Resampling", Image).LANCZOS
                fitted = ImageOps.fit(pil_img, (168, 325), method=resample_filter, centering=(0.5, 0.25))
                self.inst_preview_photo = ImageTk.PhotoImage(fitted)
                self.inst_preview_canvas.create_image(0, 0, anchor="nw", image=self.inst_preview_photo)
                return
            except Exception:
                pass

        self.inst_preview_canvas.create_rectangle(0, 0, 168, 325, fill="#e8ece8", outline="")
        self.inst_preview_canvas.create_text(84, 140, text="CALL OF DUTY", fill="#222222", font=("Impact", 18))
        self.inst_preview_canvas.create_text(84, 175, text="CoD4", fill="#4ca618", font=("Impact", 26))

    def _browse_inst_payload(self):
        p = filedialog.askopenfilename(
            title=f"Selecione o pacote {PAYLOAD_FILENAME}",
            initialdir=self.base_dir,
            filetypes=[("Pacote de Tradução (.dat)", "*.dat"), ("Todos os arquivos", "*.*")]
        )
        if p:
            self.inst_payload_path_var.set(p)
            self._save_config_and_memory()

    def _browse_inst_sidebar_img(self):
        p = filedialog.askopenfilename(
            title="Selecione a imagem lateral (JPG ou PNG)",
            initialdir=self.base_dir,
            filetypes=[("Imagens", "*.jpg *.jpeg *.png"), ("Todos os arquivos", "*.*")]
        )
        if p:
            self.inst_sidebar_img_var.set(p)
            self._update_inst_sidebar_preview()
            self._save_config_and_memory()

    def _browse_inst_ico(self):
        p = filedialog.askopenfilename(
            title="Selecione o ícone do executável (.ico)",
            initialdir=self.base_dir,
            filetypes=[("Ícone do Windows (.ico)", "*.ico"), ("Todos os arquivos", "*.*")]
        )
        if p:
            self.inst_ico_path_var.set(p)
            self._save_config_and_memory()

    def open_dist_folder(self):
        os.makedirs(self.dist_dir, exist_ok=True)
        if os.name == "nt":
            os.startfile(self.dist_dir)

    def _generate_standalone_installer_script(self, target_script_path, for_distribution=False):
        """for_distribution=True: script do .EXE final — não embute os caminhos locais do desenvolvedor
        (pasta do jogo, OAT, payload, imagem e ícone já vão empacotados dentro do .EXE)."""
        code = load_installer_template()

        def dev_path(value):
            return repr("" if for_distribution else value.strip())

        replacements = {
            "__WINDOW_TITLE__": repr(self.inst_win_title_var.get().strip() or "Call of Duty Modern Warfare 2 Tradução BR v1.0"),
            "__WIZARD_HEADER_TITLE__": repr(self.inst_header_var.get().strip() or "Assistente de Instalação de Call of Duty Modern Warfare 2 Tradução BR v1.0"),
            "__TRANSLATION_VERSION__": repr(self.inst_version_var.get().strip() or "1.0"),
            "__AUTHOR_NAME__": repr(self.inst_author_var.get().strip() or "Caikera"),
            "__DISCORD_LABEL__": repr(self.inst_discord_lbl_var.get().strip() or "Discord - caikera_"),
            "__DISCORD_URL__": repr(self.inst_discord_url_var.get().strip() or "https://discord.com/users/707772507662581820"),
            "__DEV_DEFAULT_PAYLOAD__": dev_path(self.inst_payload_path_var.get()),
            "__DEV_DEFAULT_IMAGE__": dev_path(self.inst_sidebar_img_var.get()),
            "__DEV_DEFAULT_ICO__": dev_path(self.inst_ico_path_var.get()),
            "__DEV_DEFAULT_OAT__": dev_path(self.oat_dir.get()),
            "__DEV_DEFAULT_GAME__": dev_path(self.game_dir.get()),
        }
        for k, v in replacements.items():
            code = code.replace(k, v)

        with open(target_script_path, "w", encoding="utf-8") as f:
            f.write(code)
        return target_script_path

    def preview_standalone_installer_window(self):
        self._save_config_and_memory()
        py_exe = self._require_python()
        if not py_exe:
            return
        preview_script = os.path.join(self.installer_pkg_dir, "Instalador_CoD4_Preview_Runner.py")
        self._generate_standalone_installer_script(preview_script)
        subprocess.Popen([py_exe, preview_script], cwd=self.base_dir)

    def _exe_log(self, msg):
        self.root.after(
            0,
            lambda m=msg: (
                self.txt_exe_log.insert("end", m + "\n"),
                self.txt_exe_log.see("end")
            )
        )

    def build_standalone_installer_exe(self):
        if self.is_busy:
            return
        self._save_config_and_memory()

        payload = self.inst_payload_path_var.get().strip()
        if not os.path.isfile(payload):
            cand_root = os.path.join(self.base_dir, PAYLOAD_FILENAME)
            cand_pkg = os.path.join(self.installer_pkg_dir, PAYLOAD_FILENAME)
            if os.path.isfile(cand_pkg):
                payload = cand_pkg
                self.inst_payload_path_var.set(payload)
            elif os.path.isfile(cand_root):
                payload = cand_root
                self.inst_payload_path_var.set(payload)

        oat_dir = self.oat_dir.get().strip()
        img_path = self.inst_sidebar_img_var.get().strip()
        ico_path = self.inst_ico_path_var.get().strip()
        exe_name = re.sub(r'\.exe$', '', self.inst_exe_name_var.get().strip(), flags=re.IGNORECASE) or "Instalador_Traducao_CoD4_PTBR"

        linker = os.path.join(oat_dir, "Linker.exe")
        unlinker = os.path.join(oat_dir, "Unlinker.exe")

        if not os.path.isfile(payload):
            messagebox.showwarning(
                "Pacote .DAT Ausente",
                f"O arquivo '{PAYLOAD_FILENAME}' ainda não foi gerado!\n\n"
                "Clique primeiro no botão '🔄 1. Atualizar Pacote .DAT Agora' logo acima."
            )
            return

        if not os.path.isfile(linker):
            messagebox.showerror("Linker.exe Ausente", "Copie o OAT (Linker.exe e Unlinker.exe) para a pasta OAT deste "
                                 f"Studio:\n\n{self.local_oat_dir}")
            return

        py_exe = self._require_python()
        if not py_exe:
            return

        self.txt_exe_log.delete("1.0", "end")
        self.btn_build_exe.config(state="disabled")

        def worker():
            self.is_busy = True
            work_tmp_dir = os.path.join(self.installer_pkg_dir, "build_tmp")
            runner_script = os.path.join(self.installer_pkg_dir, "_standalone_installer_build_entry.py")
            spec_file = os.path.join(self.installer_pkg_dir, f"{exe_name}.spec")

            try:
                self._exe_log("======================================================================")
                self._exe_log(f"🔨 INICIANDO CONSTRUÇÃO DO INSTALADOR MULTITHREAD: {exe_name}.exe")
                self._exe_log(f"• Interpretador Python detectado: {py_exe}")
                self._exe_log("======================================================================\n")

                chk_pyinst = subprocess.run(
                    [py_exe, "-m", "PyInstaller", "--version"],
                    capture_output=True, text=True, errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                if chk_pyinst.returncode != 0:
                    self._exe_log("• PyInstaller não encontrado. Instalando automaticamente via pip...")
                    subprocess.check_call([py_exe, "-m", "pip", "install", "pyinstaller", "pillow"])

                os.makedirs(self.installer_pkg_dir, exist_ok=True)
                self._generate_standalone_installer_script(runner_script, for_distribution=True)
                self._exe_log(f"• Script-base do instalador gerado: {runner_script}")

                staged_payload = os.path.join(self.installer_pkg_dir, PAYLOAD_FILENAME)
                if not self._is_same_file(payload, staged_payload):
                    try:
                        shutil.copy2(payload, staged_payload)
                    except Exception as e:
                        # Não continua: embutiria um pacote .DAT antigo/desatualizado sem o usuário perceber
                        self._exe_log(f"\n❌ Não foi possível copiar o pacote .DAT selecionado para '{staged_payload}':\n   {e}")
                        self._exe_log("   Feche programas que estejam usando o arquivo (ex.: instalador de teste aberto) e tente novamente.")
                        return
                self._exe_log(f"• Pacote de tradução validado: {staged_payload} ({os.path.getsize(staged_payload)/1024.0:,.1f} KB)")

                sep = ";" if os.name == "nt" else ":"
                cmd = [
                    py_exe, "-m", "PyInstaller",
                    "--noconfirm", "--onefile", "--noconsole",
                    "--name", exe_name,
                    "--distpath", self.dist_dir,
                    "--workpath", work_tmp_dir,
                    "--specpath", self.installer_pkg_dir,
                    "--hidden-import", "PIL",
                    "--hidden-import", "PIL._tkinter_finder",
                    "--add-data", f"{staged_payload}{sep}.",
                    "--add-data", f"{linker}{sep}oat",
                ]

                if os.path.isfile(unlinker):
                    cmd.extend(["--add-data", f"{unlinker}{sep}oat"])

                if ico_path and os.path.isfile(ico_path):
                    self._exe_log(f"• Aplicando ícone personalizado (.ico): {ico_path}")
                    cmd.extend(["--icon", ico_path, "--add-data", f"{ico_path}{sep}."])
                elif img_path and os.path.isfile(img_path) and HAS_PIL:
                    try:
                        auto_ico = os.path.join(self.installer_pkg_dir, "icone.ico")
                        im = Image.open(img_path).convert("RGBA")
                        ImageOps.fit(im, (64, 64)).save(auto_ico, format="ICO")
                        cmd.extend(["--icon", auto_ico, "--add-data", f"{auto_ico}{sep}."])
                        self._exe_log("• Ícone (.ico) gerado automaticamente a partir da imagem lateral!")
                    except Exception:
                        pass

                if img_path and os.path.isfile(img_path):
                    ext = os.path.splitext(img_path)[1].lower() or ".jpg"
                    staged_img = os.path.join(self.installer_pkg_dir, f"lateral{ext}")
                    if not self._is_same_file(img_path, staged_img):
                        try:
                            shutil.copy2(img_path, staged_img)
                        except Exception as e:
                            self._exe_log(f"• Aviso ao sincronizar arte lateral: {e}")
                    self._exe_log(f"• Embutindo arte lateral: {staged_img}")
                    cmd.extend(["--add-data", f"{staged_img}{sep}."])

                dll_count = 0
                for fname in os.listdir(oat_dir):
                    if fname.lower().endswith(".dll"):
                        cmd.extend(["--add-data", f"{os.path.join(oat_dir, fname)}{sep}oat"])
                        dll_count += 1
                self._exe_log(f"• Embutindo Linker.exe, Unlinker.exe e {dll_count} arquivo(s) .DLL do OAT.")

                cmd.append(runner_script)

                self._exe_log("\n-> Executando PyInstaller (aguarde de 1 a 2 minutos)...\n")
                proc = subprocess.Popen(
                    cmd, cwd=self.base_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, errors="replace", creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                for line in proc.stdout:
                    self._exe_log(line.rstrip())
                proc.wait()

                self._exe_log("\n• Limpando arquivos temporários de compilação (build_tmp, .spec, runner)...")
                shutil.rmtree(work_tmp_dir, ignore_errors=True)
                shutil.rmtree(os.path.join(self.base_dir, "__pycache__"), ignore_errors=True)
                for f_tmp in (runner_script, spec_file):
                    if os.path.isfile(f_tmp):
                        try:
                            os.remove(f_tmp)
                        except Exception:
                            pass

                dist_exe = os.path.join(self.dist_dir, f"{exe_name}.exe")
                if proc.returncode == 0 and os.path.isfile(dist_exe):
                    size_mb = os.path.getsize(dist_exe) / (1024.0 * 1024.0)
                    self._exe_log("\n======================================================================")
                    self._exe_log("🎉 SUCESSO! SEU INSTALADOR STANDALONE (.EXE MULTITHREAD) ESTÁ PRONTO!")
                    self._exe_log(f"   Arquivo: {dist_exe}")
                    self._exe_log(f"   Tamanho: {size_mb:,.2f} MB")
                    self._exe_log(f"   Inclui: Textos .STR + Legendas de Vídeo (.CSV no {VIDEO_CSV_FF}.ff) + Backup EN!")
                    self._exe_log("======================================================================")
                    if os.name == "nt":
                        os.startfile(self.dist_dir)
                else:
                    self._exe_log("\n❌ O PyInstaller reportou falha. Verifique as mensagens acima.")

            except Exception:
                err_t = traceback.format_exc()
                logging.error(err_t)
                self._exe_log("\n[ERRO NA CONSTRUÇÃO DO .EXE]:\n" + err_t)
            finally:
                self.is_busy = False
                self.root.after(0, lambda: self.btn_build_exe.config(state="normal"))

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    def open_installer_pkg_folder(self):
        os.makedirs(self.installer_pkg_dir, exist_ok=True)
        if os.name == "nt":
            os.startfile(self.installer_pkg_dir)

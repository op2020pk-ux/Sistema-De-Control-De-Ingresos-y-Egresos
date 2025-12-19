# ===== Este es un sistema de control de ingreos sea: (Diario, Semanal, Quibcenal o Mensual) ===== #

# ===== Librerias Utilizadas para la lectura correcta del sistema ===== #

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import sqlite3
import hashlib # Necesario para hashear contraseñas
from datetime import datetime
import locale
import calendar 
import os 
import sys 
import subprocess 
import shutil # Necesario para copiar archivos

# --- Importar ReportLab para PDF ---
try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    # Importante: Añadir Image para el gráfico
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image 
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch 
    PDF_ENABLED = True
except ImportError:
    PDF_ENABLED = False
    print("Advertencia: La librería 'reportlab' no está instalada. La generación de PDF está deshabilitada.")

# --- Importar Matplotlib para gráficos ---
try:
    import matplotlib.pyplot as plt
    MATPLOTLIB_ENABLED = True
    
    # --- Importar para integrar Matplotlib con Tkinter (NUEVO) ---
    try:
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        TKAGG_ENABLED = True
    except ImportError:
        TKAGG_ENABLED = False
        print("Advertencia: No se encontró el backend 'FigureCanvasTkAgg'. La visualización de gráficos en la ventana está deshabilitada.")

except ImportError:
    MATPLOTLIB_ENABLED = False
    TKAGG_ENABLED = False
    print("Advertencia: La librería 'matplotlib' no está instalada. La generación y visualización de gráficos está deshabilitada.")


# Configurar el locale para obtener nombres de días y meses en español
try:
    locale.setlocale(locale.LC_TIME, 'es_ES.UTF-8')
except locale.Error:
    try:
        # Intento alternativo para algunos sistemas operativos
        locale.setlocale(locale.LC_TIME, 'es_ES')
    except locale.Error:
        # Fallback si no se puede configurar el idioma
        print("Advertencia: No se pudo configurar el idioma español para las fechas.")








# ----------------------------------------------------------------------
# --- CLASE DE GESTIÓN DE BASE DE DATOS DE REGISTROS (Database) ---
# ----------------------------------------------------------------------
class Database:
    """Clase para manejar las operaciones con SQLite para los movimientos (ingresos/egresos), filtrados por usuario."""
    def __init__(self, db_name="registros.db"):
        self.db_name = db_name # Almacenar el nombre del archivo DB
        self.conn = sqlite3.connect(db_name)
        self.cursor = self.conn.cursor()
        self.create_table()

    def create_table(self):
        """Crea la tabla de movimientos si no existe, incluyendo la columna 'username'."""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS movimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL,
                dia TEXT NOT NULL,
                asistencia TEXT NOT NULL,
                tipo TEXT NOT NULL,
                monto_ingreso REAL DEFAULT 0.0,
                monto_egreso REAL DEFAULT 0.0,
                username TEXT NOT NULL  -- Clave para la segregación de datos
            )
        """)
        self.conn.commit()

    def insert_record(self, username, fecha, dia, asistencia, tipo, monto_ingreso, monto_egreso):
        """Inserta un nuevo registro asociado al usuario."""
        self.cursor.execute("""
            INSERT INTO movimientos (username, fecha, dia, asistencia, tipo, monto_ingreso, monto_egreso)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (username, fecha, dia, asistencia, tipo, monto_ingreso, monto_egreso))
        self.conn.commit()
        return self.cursor.lastrowid

    def fetch_all(self, username):
        """Recupera todos los registros ordenados por ID descendente, filtrados por usuario."""
        self.cursor.execute("SELECT * FROM movimientos WHERE username=? ORDER BY id DESC", (username,))
        return self.cursor.fetchall()
        
    def fetch_all_for_calculations(self, username):
        """Recupera solo los montos para calcular totales, filtrados por usuario."""
        self.cursor.execute("SELECT monto_ingreso, monto_egreso FROM movimientos WHERE username=?", (username,))
        return self.cursor.fetchall()

    def fetch_by_date(self, fecha, username):
        """Busca registros por fecha (dd-mm-aaaa), filtrados por usuario."""
        self.cursor.execute("SELECT * FROM movimientos WHERE fecha=? AND username=? ORDER BY id DESC", (fecha, username))
        return self.cursor.fetchall()

    def fetch_income_records(self, username):
        """Recupera solo los registros de tipo 'ingreso', filtrados por usuario."""
        self.cursor.execute("SELECT * FROM movimientos WHERE tipo='ingreso' AND username=? ORDER BY id DESC", (username,))
        return self.cursor.fetchall()

    def fetch_by_month(self, month, year, username):
        """Recupera registros por mes, año y usuario (formato DD-MM-AAAA)."""
        search_pattern = f"%-{month:02d}-{year}"
        self.cursor.execute("SELECT * FROM movimientos WHERE fecha LIKE ? AND username=? ORDER BY fecha ASC", (search_pattern, username))
        return self.cursor.fetchall()

    def get_available_years(self, username):
        """Obtiene una lista de años únicos registrados por el usuario en la base de datos."""
        self.cursor.execute("SELECT DISTINCT SUBSTR(fecha, 7, 4) FROM movimientos WHERE username=? ORDER BY 1 DESC", (username,))
        years = [row[0] for row in self.cursor.fetchall()]
        valid_years = sorted([y for y in years if y.isdigit()], reverse=True)
        current_year = str(datetime.now().year)
        if current_year not in valid_years:
            valid_years.insert(0, current_year)
        return valid_years
    
    # NUEVO: Eliminar todos los registros asociados a un usuario
    def delete_records_by_user(self, username):
        """Elimina todos los registros de movimientos asociados a un nombre de usuario específico."""
        self.cursor.execute("DELETE FROM movimientos WHERE username=?", (username,))
        self.conn.commit()
        return self.cursor.rowcount

    def update_record(self, id, username, fecha, dia, asistencia, tipo, monto_ingreso, monto_egreso):
        """Modifica un registro existente por ID, asegurando que pertenezca al usuario."""
        self.cursor.execute("""
            UPDATE movimientos SET fecha=?, dia=?, asistencia=?, tipo=?, monto_ingreso=?, monto_egreso=?
            WHERE id=? AND username=?
        """, (fecha, dia, asistencia, tipo, monto_ingreso, monto_egreso, id, username))
        self.conn.commit()
        
    def close(self):
        """Cierra la conexión explícitamente."""
        if self.conn:
             self.conn.close()

    def __del__(self):
        """Cierra la conexión al eliminar el objeto."""
        try:
            self.close()
        except Exception:
            pass 







# ----------------------------------------------------------------------
# --- CLASE DE GESTIÓN DE BASE DE DATOS DE CONFIGURACIÓN (ConfigDBManager) ---
# ----------------------------------------------------------------------
class ConfigDBManager:
    """Clase para manejar las configuraciones del sistema (Ej. símbolo de moneda)."""
    def __init__(self, db_name="registros.db"):
        self.conn = sqlite3.connect(db_name)
        self.cursor = self.conn.cursor()
        self.create_config_table()

    def create_config_table(self):
        """Crea la tabla de configuración si no existe e inserta el valor por defecto si es necesario."""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS configuracion (
                clave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            )
        """)
        self.conn.commit()
        # Asegurar que la clave de moneda exista con valor por defecto
        self.set_setting_if_not_exists("moneda_simbolo", "Bs.")

    def set_setting_if_not_exists(self, clave, default_valor):
        """Inserta un valor por defecto si la clave no existe."""
        self.cursor.execute("SELECT valor FROM configuracion WHERE clave=?", (clave,))
        if self.cursor.fetchone() is None:
            self.cursor.execute("INSERT INTO configuracion (clave, valor) VALUES (?, ?)", (clave, default_valor))
            self.conn.commit()

    def get_currency_symbol(self):
        """Obtiene el símbolo de la moneda actual."""
        self.cursor.execute("SELECT valor FROM configuracion WHERE clave='moneda_simbolo'")
        result = self.cursor.fetchone()
        return result[0] if result else "Bs." # Fallback por si acaso

    def set_currency_symbol(self, new_symbol):
        """Establece un nuevo símbolo de moneda."""
        self.cursor.execute("UPDATE configuracion SET valor=? WHERE clave='moneda_simbolo'", (new_symbol,))
        self.conn.commit()

    def close(self):
        """Cierra la conexión explícitamente."""
        if self.conn:
             self.conn.close()

    def __del__(self):
        """Cierra la conexión al eliminar el objeto."""
        try:
            self.close()
        except Exception:
            pass 







            
# ----------------------------------------------------------------------
# --- CLASE DE GESTIÓN DE BASE DE DATOS DE USUARIOS (UserDBManager) ---
# ----------------------------------------------------------------------
class UserDBManager:
    """Clase para manejar las operaciones con SQLite para los usuarios."""
    def __init__(self, db_name="registros.db"):
        self.db_name = db_name # Almacenar el nombre del archivo DB
        self.conn = sqlite3.connect(db_name)
        self.cursor = self.conn.cursor()
        self.create_user_table()
        # Instancia de Database para las operaciones de limpieza de registros
        self.db = Database(db_name) 


    def create_user_table(self):
        """Crea la tabla de usuarios si no existe y añade la columna de contraseña si es necesario."""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT UNIQUE NOT NULL,
                password TEXT
            )
        """)
        self.conn.commit()
        # Asegurar que el usuario 'Admin' exista por defecto si la tabla estaba vacía
        self.ensure_default_user()

    def ensure_default_user(self):
        """Asegura que el usuario 'Admin' exista si no hay otros usuarios."""
        self.cursor.execute("SELECT 1 FROM usuarios WHERE nombre = ?", ("Admin",))
        if not self.cursor.fetchone():
            # El usuario 'Admin' se inserta sin contraseña hash inicialmente para el modo de "Clave Única"
            self.cursor.execute("INSERT INTO usuarios (nombre) VALUES (?)", ("Admin",))
            self.conn.commit()

    def fetch_all_users(self):
        """Obtiene una lista de todos los nombres de usuario."""
        self.cursor.execute("SELECT nombre FROM usuarios ORDER BY nombre COLLATE NOCASE")
        return [row[0] for row in self.cursor.fetchall()]

    def register_user(self, username, password_hash):
        """Inserta un nuevo usuario con su contraseña hasheada."""
        self.cursor.execute("SELECT 1 FROM usuarios WHERE nombre = ?", (username,))
        if self.cursor.fetchone():
            return False # Usuario ya existe
        
        self.cursor.execute("INSERT INTO usuarios (nombre, password) VALUES (?, ?)", (username, password_hash))
        self.conn.commit()
        return True
        
    def get_user_password_hash(self, username):
        """
        Obtiene el hash de la contraseña almacenada para el usuario.
        Retorna el hash (string) o None si no se encuentra o no tiene contraseña.
        """
        self.cursor.execute("SELECT password FROM usuarios WHERE nombre = ?", (username,))
        result = self.cursor.fetchone()
        return result[0] if result and result[0] else None
        
    # NUEVO: Cambiar la contraseña de un usuario
    def change_user_password(self, username, new_password_hash):
        """Actualiza la contraseña hasheada de un usuario."""
        self.cursor.execute("UPDATE usuarios SET password = ? WHERE nombre = ?", (new_password_hash, username))
        self.conn.commit()
        return self.cursor.rowcount > 0

    # NUEVO: Eliminar un usuario (y sus registros)
    def delete_user(self, username):
        """Elimina un usuario de la tabla de usuarios y todos sus registros asociados."""
        if username == "Admin":
            return False, "No se puede eliminar al usuario 'Admin'."

        # 1. Eliminar registros de movimientos del usuario
        self.db.delete_records_by_user(username)

        # 2. Eliminar el usuario de la tabla de usuarios
        self.cursor.execute("DELETE FROM usuarios WHERE nombre = ?", (username,))
        self.conn.commit()
        
        return self.cursor.rowcount > 0, "Usuario y sus registros eliminados."

    def close(self):
        """Cierra la conexión explícitamente."""
        if self.conn:
             self.conn.close()

    def __del__(self):
        """Cierra la conexión al eliminar el objeto."""
        try:
            self.close()
        except Exception:
            pass 








# ----------------------------------------------------------------------
# --- CLASE: VENTANA DE CONFIGURACIÓN DE MONEDA (CurrencyConfigWindow) ---
# ----------------------------------------------------------------------
class CurrencyConfigWindow(tk.Toplevel):
    """Ventana para configurar el símbolo de la moneda base."""
    def __init__(self, master, config_manager, registry_window_callback):
        super().__init__(master)
        self.title("Cambiar Tipo De Moneda")
        self.geometry("350x250")
        self.resizable(False, False)
        self.config_manager = config_manager
        self.registry_window_callback = registry_window_callback # Callback para actualizar RegistryWindow
        
        # Centrar la ventana
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}')
        
        self.current_symbol = tk.StringVar(value=self.config_manager.get_currency_symbol())
        self.new_symbol = tk.StringVar()
        
        self.create_widgets()


    def create_widgets(self):
        """Crea los elementos de la interfaz."""
        main_frame = ttk.Frame(self, padding="20")
        main_frame.pack(expand=True, fill="both")
        
        ttk.Label(main_frame, text="Símbolo de Moneda Actual:").pack(pady=5)
        ttk.Label(main_frame, textvariable=self.current_symbol, 
                  font=('Arial', 14, 'bold'), foreground="#007BFF").pack(pady=5)
        
        ttk.Separator(main_frame, orient='horizontal').pack(fill='x', pady=10)
        
        ttk.Label(main_frame, text="Nuevo Símbolo (Máx 4 caracteres, ej: $, Bs.):").pack(pady=5)
        self.entry_symbol = ttk.Entry(main_frame, textvariable=self.new_symbol, width=10, justify='center', font=('Arial', 12))
        self.entry_symbol.pack(pady=5)
                   
        ttk.Button(main_frame, text="Guardar y Aplicar", command=self.save_currency).pack(pady=15, fill="x")

    def save_currency(self):
        """Guarda el nuevo símbolo de moneda y actualiza la ventana principal."""
        symbol = self.new_symbol.get().strip()
        
        if not symbol:
            messagebox.showwarning("Advertencia", "El símbolo de moneda no puede estar vacío.")
            return
            
        if len(symbol) > 4:
            messagebox.showwarning("Advertencia", "El símbolo de moneda no debe exceder los 4 caracteres.")
            return
            
        try:
            self.config_manager.set_currency_symbol(symbol)
            messagebox.showinfo("Éxito", f"Símbolo de moneda cambiado a: {symbol}. La aplicación se actualizará.")
            
            self.current_symbol.set(symbol)
            
            # Callback para actualizar la ventana principal de registros y recargar datos
            self.registry_window_callback() 
            
            self.destroy()
            
        except Exception as e:
            messagebox.showerror("Error", f"Error al guardar la configuración: {e}")

# ... (código anterior)



class UserManagementWindow(tk.Toplevel):
    """Ventana para gestionar usuarios (creación, cambio de clave, eliminación) y sus registros."""
    def __init__(self, master, user_manager, current_user, auth_window):
        super().__init__(master)
        self.title(f"Gestión de Usuarios - Sesión: {current_user}")
        self.geometry("450x350") # <<-- ESTA LÍNEA DEBE CAMBIARSE
        self.resizable(False, False)
        self.user_manager = user_manager

# ... (código posterior)







# ----------------------------------------------------------------------
# --- CLASE: VENTANA DE GESTIÓN DE USUARIOS (UserManagementWindow) ---
# ----------------------------------------------------------------------
class UserManagementWindow(tk.Toplevel):
    """Ventana para gestionar usuarios (creación, cambio de clave, eliminación) y sus registros."""
    def __init__(self, master, user_manager, current_user, auth_window):
        super().__init__(master)
        self.title(f"Gestión de Usuarios - Sesión: {current_user}")
        self.geometry("350x350") # <<-- MODIFICADO
        self.resizable(False, False)
        self.user_manager = user_manager
        self.current_user = current_user
        self.auth_window = auth_window
        
        # Centrar la ventana (Mantenido)
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}') # Esta línea mantendrá el centrado con la nueva geometría
        self.create_widgets()
        self.load_users()








# ----------------------------------------------------------------------
# --- CLASE: VENTANA DE GESTIÓN DE BASES DE DATOS (DBManagementWindow) ---
# ----------------------------------------------------------------------
class DBManagementWindow(tk.Toplevel):
    """Ventana para gestionar la exportación e importación del archivo de base de datos."""
    
    # El archivo de BD está hardcodeado como "registros.db"
    DB_FILE_NAME = "registros.db"
    
    def __init__(self, master, current_user, auth_window):
        super().__init__(master)
        self.title("Gestión de Base de Datos")
        self.geometry("400x300")
        self.resizable(False, False)
        self.current_user = current_user
        self.auth_window = auth_window
        
        # Centrar la ventana
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}')
        
        self.create_widgets()

    def create_widgets(self):
        """Crea los elementos de la interfaz de gestión de bases de datos."""
        main_frame = ttk.Frame(self, padding="20")
        main_frame.pack(expand=True, fill="both")
        
        ttk.Label(main_frame, text="Operaciones de Respaldo y Migración", font=('Arial', 12, 'bold')).pack(pady=10)
        
        ttk.Label(main_frame, text=f"Archivo principal: {self.DB_FILE_NAME}", 
                  font=('Arial', 10, 'italic'), foreground="gray").pack(pady=5)
        
        # Botón para Exportar/Respaldar
        ttk.Button(main_frame, text="Exportar/Respaldar Base de Datos", 
                   command=self.export_database).pack(pady=10, fill="x")
                   
        # Botón para Importar/Restaurar (Requiere Admin)
        if self.current_user == "Admin":
            ttk.Button(main_frame, text="Importar/Restaurar Base de Datos", 
                       command=self.import_database, style='Danger.TButton').pack(pady=10, fill="x")
        else:
            ttk.Label(main_frame, text="La Importación solo está disponible para el usuario 'Admin'.", 
                      foreground="red").pack(pady=10)
                   
        ttk.Button(main_frame, text="Volver", command=self.destroy).pack(pady=15, fill="x")
        
        # Estilo para el botón de Importar (opcional, para destacar la importancia)
        style = ttk.Style()
        style.configure('Danger.TButton', foreground='white', background='#CC0000')

    def export_database(self):
        """Permite al usuario seleccionar la ubicación para guardar una copia de la base de datos actual."""
        
        # El nombre sugerido para el archivo de respaldo
        backup_name = f"respaldo_registros_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        
        # Abrir el diálogo para guardar el archivo
        dest_path = filedialog.asksaveasfilename(
            defaultextension=".db",
            initialfile=backup_name,
            filetypes=[("Archivos de Base de Datos SQLite", "*.db"), ("Todos los archivos", "*.*")],
            title="Seleccione dónde guardar la copia de seguridad"
        )
        
        if dest_path:
            try:
                # Copiar el archivo actual (registros.db) a la ruta seleccionada
                shutil.copyfile(self.DB_FILE_NAME, dest_path)
                messagebox.showinfo("Exportación Exitosa", 
                                    f"La base de datos fue exportada correctamente a:\n{dest_path}")
            except FileNotFoundError:
                messagebox.showerror("Error", 
                                     f"Error: No se encontró el archivo de base de datos principal: {self.DB_FILE_NAME}")
            except Exception as e:
                messagebox.showerror("Error de Exportación", 
                                     f"Ocurrió un error al copiar el archivo:\n{e}")

    def import_database(self):
        """
        Permite al usuario seleccionar un archivo de base de datos para reemplazar el archivo actual.
        Solo accesible si current_user == "Admin".
        """
        
        # Reconfirmación de seguridad
        if not messagebox.askyesno("Confirmar Importación",
                                   "¡ADVERTENCIA CRÍTICA!\n\n"
                                   "Al importar una base de datos, el archivo actual "
                                   f"({self.DB_FILE_NAME}) será REEMPLAZADO COMPLETAMENTE. "
                                   "Todos los datos de usuarios y movimientos actuales se perderán.\n\n"
                                   "¿Desea continuar con la IMPORTACIÓN?",
                                   icon='error'):
            return

        # Abrir el diálogo para seleccionar el archivo a importar
        source_path = filedialog.askopenfilename(
            defaultextextension=".db",
            filetypes=[("Archivos de Base de Datos SQLite", "*.db"), ("Todos los archivos", "*.*")],
            title="Seleccione el archivo .db para importar"
        )
        
        if source_path:
            # Segunda confirmación antes de la operación destructiva
            if not messagebox.askyesno("Confirmación Final",
                                       f"¿Está SEGURO de reemplazar la base de datos "
                                       f"con el archivo:\n\n{source_path}?",
                                       icon='warning'):
                return
                
            try:
                # Cerrar todas las conexiones activas a la base de datos antes de reemplazar
                # Es crucial cerrar las conexiones en AuthWindow y RegistryWindow
                
                # Cerrar las conexiones en AuthWindow (a través del master de esta ventana, que es RegistryWindow, y su master)
                if hasattr(self.master.master, 'user_manager') and self.master.master.user_manager:
                    self.master.master.user_manager.close()
                if hasattr(self.master.master, 'config_manager') and self.master.master.config_manager:
                    self.master.master.config_manager.close()

                # Cerrar la conexión en RegistryWindow (el master directo)
                if hasattr(self.master, 'db') and self.master.db:
                    self.master.db.close()
                
                # Reemplazar el archivo
                shutil.copyfile(source_path, self.DB_FILE_NAME)
                
                messagebox.showinfo("Importación Exitosa", 
                                    "Base de datos reemplazada con éxito.\n"
                                    "La aplicación se reiniciará para cargar los nuevos datos.")
                
                # Reiniciar la aplicación
                self.restart_application()
                
            except Exception as e:
                messagebox.showerror("Error de Importación", 
                                     f"Ocurrió un error al importar el archivo:\n{e}\n"
                                     "La aplicación puede requerir un reinicio manual.")

    def restart_application(self):
        """
        Cierra la aplicación actual y la reinicia de forma programática.
        """
        
        # Cierra la ventana actual y la principal (AuthWindow)
        self.master.master.destroy() 
        
        # Ejecuta el script de Python de nuevo
        python = sys.executable
        os.execl(python, python, *sys.argv)









# ----------------------------------------------------------------------
# --- CLASE DE VENTANA DE GESTIÓN DE USUARIOS (UserManagementWindow) ---
# ----------------------------------------------------------------------
class UserManagementWindow(tk.Toplevel):
    """Ventana para gestionar usuarios (cambio de clave y eliminación)."""
    def __init__(self, master, user_manager, current_user, auth_window):
        super().__init__(master)
        self.title(f"Gestión de Usuarios - Sesión: {current_user}")
        self.geometry("450x350")
        self.resizable(False, False)
        self.user_manager = user_manager
        self.current_user = current_user
        self.auth_window = auth_window
        
        # Centrar la ventana (Mantenido)
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}')
        
        self.create_widgets()
        self.load_users()

    def create_widgets(self):
        """Crea los elementos de la interfaz de gestión de usuarios."""
        main_frame = ttk.Frame(self, padding="15")
        main_frame.pack(expand=True, fill="both")
        
        # --- Panel de Lista de Usuarios ---
        list_frame = ttk.LabelFrame(main_frame, text="Usuarios Registrados", padding="10")
        list_frame.pack(side="left", fill="y", padx=10)

        self.user_list = tk.Listbox(list_frame, height=10, width=20, font=('Arial', 10))
        self.user_list.pack(pady=5, padx=5, fill="y")
        self.user_list.bind('<<ListboxSelect>>', self.select_user)
        
        # --- Panel de Acciones ---
        action_frame = ttk.LabelFrame(main_frame, text="Acciones", padding="10")
        action_frame.pack(side="right", fill="both", padx=10, expand=True)

        self.selected_username = tk.StringVar(value="Ninguno Seleccionado")
        
        ttk.Label(action_frame, text="Usuario Seleccionado:", font=('Arial', 10)).pack(pady=5)
        ttk.Label(action_frame, textvariable=self.selected_username, 
                  font=('Arial', 10, 'bold'), foreground="#007BFF").pack(pady=5)
        
        ttk.Separator(action_frame, orient='horizontal').pack(fill='x', pady=10)
        
        # Botón para Cambiar Contraseña (implementado en AuthWindow)
        ttk.Button(action_frame, text="Cambiar Contraseña", 
                   command=self.change_password).pack(pady=5, fill="x")
                   
        # Botón para Eliminar Usuario (solo Admin)
        ttk.Button(action_frame, text="Eliminar Usuario (Solo Admin)", 
                   command=self.delete_selected_user).pack(pady=15, fill="x")
                   
        # Botón para Volver
        ttk.Button(action_frame, text="Volver", command=self.destroy).pack(pady=10, fill="x")

    def load_users(self):
        """Carga la lista de usuarios en el Listbox."""
        self.user_list.delete(0, tk.END)
        users = self.user_manager.fetch_all_users()
        for user in users:
            self.user_list.insert(tk.END, user)

    def select_user(self, event):
        """Actualiza la etiqueta cuando se selecciona un usuario de la lista."""
        try:
            selected_index = self.user_list.curselection()[0]
            username = self.user_list.get(selected_index)
            self.selected_username.set(username)
        except IndexError:
            self.selected_username.set("Ninguno Seleccionado")
            
    def change_password(self):
        """Permite al usuario seleccionado cambiar su contraseña."""
        username = self.selected_username.get()
        if username == "Ninguno Seleccionado":
            messagebox.showwarning("Advertencia", "Seleccione un usuario de la lista primero.")
            return

        if username == "Admin":
            messagebox.showwarning("Advertencia", "El usuario 'Admin' utiliza la Clave Única hardcodeada. No se puede cambiar su 'contraseña' aquí.")
            return
            
        # Solo se permite cambiar la contraseña del usuario actualmente autenticado
        if username != self.current_user:
             messagebox.showerror("Error de Permiso", f"Solo puede cambiar la clave de su propia cuenta ({self.current_user}).")
             return

        new_password = simpledialog.askstring("Nueva Contraseña", f"Ingrese la nueva contraseña para '{username}':", show="*", parent=self)
        if new_password is None:
            return

        confirm = simpledialog.askstring("Confirmar Contraseña", "Repita la nueva contraseña:", show="*", parent=self)
        if confirm is None:
            return

        if new_password != confirm:
            messagebox.showerror("Error", "Las contraseñas no coinciden.")
            return

        if len(new_password) < 4:
            messagebox.showerror("Error", "La contraseña debe tener al menos 4 caracteres.")
            return

        # Guardar nueva contraseña como hash SHA-256
        new_pwd_hash = hashlib.sha256(new_password.encode('utf-8')).hexdigest()

        if self.user_manager.change_user_password(username, new_pwd_hash):
            messagebox.showinfo("Éxito", f"Contraseña de '{username}' cambiada correctamente.")
        else:
            messagebox.showerror("Error", f"No se pudo actualizar la contraseña de '{username}'.")
            
    def delete_selected_user(self):
        """Elimina el usuario seleccionado, solo si el usuario actual es 'Admin'."""
        
        # 1. Verificar si el usuario actual es 'Admin'
        if self.current_user != "Admin":
            messagebox.showerror("Acceso Denegado", "Solo el usuario 'Admin' puede eliminar cuentas.")
            return

        username_to_delete = self.selected_username.get()
        
        if username_to_delete == "Ninguno Seleccionado":
            messagebox.showwarning("Advertencia", "Seleccione un usuario para eliminar.")
            return
            
        if username_to_delete == "Admin":
            messagebox.showerror("Error", "El usuario 'Admin' no puede ser eliminado.")
            return
            
        # 2. Confirmación de eliminación
        response = messagebox.askyesno("Confirmar Eliminación", 
                                       f"¿Está seguro de que desea eliminar a '{username_to_delete}'? "
                                       f"Se perderán TODOS sus registros de movimientos.", 
                                       icon='warning')
        
        if response:
            success, message = self.user_manager.delete_user(username_to_delete)
            
            if success:
                messagebox.showinfo("Éxito", f"Usuario '{username_to_delete}' eliminado exitosamente. {message}")
                self.load_users() # Recargar la lista
                self.selected_username.set("Ninguno Seleccionado")
                
                # Opcional: Recargar el combobox de la ventana de autenticación
                self.auth_window.load_user_combobox()

            else:
                messagebox.showerror("Error", f"No se pudo eliminar al usuario: {message}")









# ----------------------------------------------------------------------
# --- CLASE DE VENTANA DE CONFIGURACIÓN GENERAL (SettingsWindow) ---
# ----------------------------------------------------------------------
class SettingsWindow(tk.Toplevel):
    """Ventana para configuraciones generales del sistema."""
    
    def __init__(self, master, current_user, auth_window, config_manager): # AÑADIR config_manager
        super().__init__(master)
        self.title("Configuración del Sistema")
        self.geometry("350x250")
        self.resizable(False, False)
        self.master = master
        self.current_user = current_user # Guardar el usuario actual
        self.auth_window = auth_window   # Guardar la instancia de AuthWindow
        self.config_manager = config_manager # Guardar la instancia de ConfigDBManager
        
        # Centrar la ventana (Mantenido)
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}')
        
        self.protocol("WM_DELETE_WINDOW", self.on_close) 
        self.create_widgets()

    def on_close(self):
        """Maneja el evento de cierre de la ventana secundaria (Volver a RegistryWindow)."""
        self.destroy() 
        self.master.deiconify() # Muestra de nuevo la ventana de registros
        
    def open_user_management(self):
        """Abre la ventana de gestión de usuarios."""
        # Pasar la instancia de UserDBManager y el usuario actual
        UserManagementWindow(self, self.auth_window.user_manager, self.current_user, self.auth_window)
        
    # MÉTODO: Abrir la ventana de gestión de Base de Datos
    def open_db_management(self):
        """Abre la ventana de gestión de exportación/importación de DB."""
        # Pasar el usuario actual y la AuthWindow (necesaria para el reinicio)
        DBManagementWindow(self, self.current_user, self.auth_window)
        
    # NUEVO MÉTODO: Abrir la ventana de configuración de moneda
    def open_currency_config(self):
        """Abre la ventana para configurar el símbolo de la moneda base."""
        # Se pasa el método de recarga de RegistryWindow (self.master) como callback
        CurrencyConfigWindow(self, self.config_manager, self.master.update_currency_and_reload)
        
    def create_widgets(self):
        """Crea los botones de configuración."""
        main_frame = ttk.Frame(self, padding="20")
        main_frame.pack(expand=True, fill="both")
        
        ttk.Label(main_frame, text="Opciones de Configuración:", 
                  font=('Arial', 12, 'bold')).pack(pady=10)
      
        # Botón de Gestión de Usuarios
        ttk.Button(main_frame, text="Gestionar Usuarios y Claves", 
                   command=self.open_user_management).pack(pady=5, fill="x")
        
        # Botón de Exportar/Importar Base de Datos
        ttk.Button(main_frame, text="Exportar/Importar Base de Datos", 
                   command=self.open_db_management).pack(pady=5, fill="x")
                   
        # Botón para configurar Moneda Base (AHORA FUNCIONAL)
        ttk.Button(main_frame, text="Configurar Moneda Base", 
                   command=self.open_currency_config).pack(pady=5, fill="x")
                   
        # Botón para volver
        ttk.Button(main_frame, text="Cerrar y Volver", command=self.on_close).pack(pady=20)










# ----------------------------------------------------------------------
# --- CLASE DE VENTANA PRINCIPAL (AuthWindow) ---
# ----------------------------------------------------------------------
class AuthWindow(tk.Tk):
    """Ventana de autenticación con clave única."""
    def __init__(self):
        super().__init__()
        self.title("Registros")
        self.geometry("200x350")
        self.resizable(False, False)

        # Titulo de bienvenida
        self.welcome_label = ttk.Label(self, text="SISTEMA LOGIN",
                                       font=('Arial', 12, 'bold'), anchor='center')
        self.welcome_label.pack(pady=15)
        
        # Centrar la ventana (Mantenido)
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f'{width}x{height}+{x}+{y}')

        # Clave Única hardcodeada (mantida para el usuario 'Admin' sin hash)
        self.KEY = "2020" 
        
        # Gestor de BD de usuarios
        self.user_manager = UserDBManager()
        # NUEVO: Gestor de configuración
        self.config_manager = ConfigDBManager() 
        
        # Variable para almacenar el usuario seleccionado
        self.selected_user = tk.StringVar() # Inicialización

        self.create_widgets()
        

    # NUEVO MÉTODO: Para recargar la lista de usuarios en el combobox (llamado desde UserManagementWindow)
    def load_user_combobox(self):
         users = self.user_manager.fetch_all_users()
         self.user_cb['values'] = users
         if users:
              self.selected_user.set(users[0])
         else:
              self.selected_user.set("Admin")
              
    # Se deja este método por si alguien quiere acceder a Settings desde AuthWindow
    def open_settings_window(self):
        """Oculta la ventana de autenticación y abre la ventana de configuración."""
        # NOTA: En este contexto, el `master` de SettingsWindow es la propia AuthWindow.
        # No tiene sentido abrir SettingsWindow desde aquí ya que necesita la RegistryWindow.
        messagebox.showinfo("Acceso", "La configuración general solo es accesible una vez iniciada la sesión.")
        return 
        

    def create_widgets(self):
        """Crea los elementos de la interfaz de la ventana de clave."""
        main_frame = ttk.Frame(self, padding="15")
        main_frame.pack(expand=True, fill="both")

        ttk.Label(main_frame, text="Usuarios:", font=('Arial', 10, 'bold')).pack(pady=5)

        # Cargar lista de usuarios desde el gestor
        users = self.user_manager.fetch_all_users()
        
        # Inicializar la variable seleccionada
        self.selected_user.set(users[0] if users else "Admin")

        # Combobox para mostrar los usuarios registrados
        self.user_cb = ttk.Combobox(main_frame, textvariable=self.selected_user,
                                    values=users, state="readonly", width=20)
        self.user_cb.pack(pady=5)
        
        ttk.Label(main_frame, text="Ingrese Clave:", font=('Arial', 10, 'bold')).pack(pady=5)

        self.key_entry = ttk.Entry(main_frame, show="*", width=15, font=('Arial', 12))
        self.key_entry.pack(pady=5)
        self.key_entry.bind('<Return>', lambda event: self.check_key())
        self.key_entry.focus_set()

        ttk.Button(main_frame, text="Acceder", command=self.check_key).pack(pady=5)
        
        ttk.Label(main_frame, text="Agregar Usuarios:", font=('Arial', 10, 'bold')).pack(pady=5)

        # Botón para registrar un nuevo usuario (delegado a una función)
        ttk.Button(main_frame, text="Registrar Nuevo Usuario", command=self.register_new_user).pack(pady=5)
        
    def register_new_user(self):
        """Registra un nuevo usuario con contraseña hasheada."""
        username = simpledialog.askstring("Nuevo Usuario", "Ingrese nombre de usuario:", parent=self)
        if not username:
            return

        password = simpledialog.askstring("Contraseña", "Ingrese contraseña:", show="*", parent=self)
        if password is None:
            return

        confirm = simpledialog.askstring("Confirmar Contraseña", "Repita la contraseña:", show="*", parent=self)
        if confirm is None:
            return

        if password != confirm:
            messagebox.showerror("Error", "Las contraseñas no coinciden.")
            return
            
        if len(password) < 4:
            messagebox.showerror("Error", "La contraseña debe tener al menos 4 caracteres.")
            return


        # Guardar contraseña como hash SHA-256
        pwd_hash = hashlib.sha256(password.encode('utf-8')).hexdigest()

        if self.user_manager.register_user(username, pwd_hash):
            messagebox.showinfo("Éxito", f"Usuario '{username}' registrado correctamente.")
            
            # Actualizar la lista del combobox de usuarios
            self.load_user_combobox()
            self.selected_user.set(username)
        else:
            messagebox.showerror("Error", f"El usuario '{username}' ya existe o hubo un error de DB.")


    def check_key(self):
        """
        Verifica la clave ingresada y si la autenticación es exitosa, 
        pasa el nombre de usuario y el config_manager a la ventana de registros.
        """
        
        username = self.selected_user.get()
        entered_key = self.key_entry.get()
        authenticated = False
        
        # 1. Obtener el hash almacenado del usuario seleccionado
        stored_hash = self.user_manager.get_user_password_hash(username)
        
        if stored_hash:
            # Si hay un hash almacenado (usuario registrado con contraseña)
            entered_key_hash = hashlib.sha256(entered_key.encode('utf-8')).hexdigest()
            if entered_key_hash == stored_hash:
                authenticated = True
        
        # 2. Manejar el caso especial del usuario 'Admin' sin hash con la clave hardcodeada original
        elif username == "Admin" and entered_key == self.KEY:
            authenticated = True
        
        # 3. Respuesta de autenticación
        if authenticated:
            self.withdraw()  # Oculta la ventana de autenticación
            # ¡PASAR EL NOMBRE DE USUARIO Y EL CONFIG_MANAGER!
            RegistryWindow(self, username, self.config_manager) 
        else:
            messagebox.showerror("Error de Acceso", "Clave incorrecta. Intente de nuevo.")
            
        # Limpiar el campo de la clave
        self.key_entry.delete(0, tk.END)








# ----------------------------------------------------------------------
# --- CLASE DE VENTANA SECUNDARIA (RegistryWindow) ---
# ----------------------------------------------------------------------
class RegistryWindow(tk.Toplevel):
    """Ventana secundaria para la gestión de registros de ingresos/egresos."""
    def __init__(self, master, current_user, config_manager): # ACEPTAR config_manager
        super().__init__(master)
        self.title(f"Gestión de Movimientos - Usuario: {current_user}") # Mostrar usuario en el título
        self.geometry("800x600") 
        # La instancia de Database se encarga de conectar y gestionar 'registros.db'
        self.db = Database() 
        self.master = master
        self.current_user = current_user # ALMACENAR EL USUARIO ACTUAL
        self.config_manager = config_manager # NUEVO: Guardar el gestor de configuración
        
        # OBTENER EL SÍMBOLO DE LA MONEDA
        self.currency_symbol = self.config_manager.get_currency_symbol() 
        
        self.state('zoomed') 
    
        
        # Variables para los totales
        self.total_ingresos_var = tk.DoubleVar(value=0.0)
        self.total_egresos_var = tk.DoubleVar(value=0.0)
        self.saldo_var = tk.DoubleVar(value=0.0)
        
        # Variables para el nuevo requerimiento
        self.records_visible = tk.BooleanVar(value=True)
        self.toggle_button_text = tk.StringVar(value="Ocultar Tabla de Registros")


        self.protocol("WM_DELETE_WINDOW", self.on_close) 
        self.create_widgets()
        self.configure_treeview_styles() 
        self.load_records() # La carga ahora es solo para el usuario actual

    def on_close(self):
        """Maneja el evento de cierre de la ventana secundaria (Volver a AuthWindow)."""
        self.destroy() 
        self.master.deiconify() 
        
    def open_settings_window(self):
        """Oculta la ventana de registros y abre la ventana de configuración."""
        self.withdraw()
        # PASAR config_manager
        SettingsWindow(self, self.current_user, self.master, self.config_manager) 
        
    def update_currency_and_reload(self):
        """Método llamado por CurrencyConfigWindow para actualizar la moneda y recargar la vista."""
        self.currency_symbol = self.config_manager.get_currency_symbol()
        # Actualizar los títulos de la tabla
        self.tree.heading("Ingreso", text=f"Monto Ingreso ({self.currency_symbol.upper()})")
        self.tree.heading("Egreso", text=f"Monto Egreso ({self.currency_symbol.upper()})")
        self.load_records() # Recargar la tabla para aplicar el nuevo símbolo


    def configure_treeview_styles(self):
        """Configura los tags del Treeview para colorear las filas."""
        style = ttk.Style()
        style.configure("Ingreso.TReeview", background="#E8F5E9", foreground="#1B5E20") 
        self.tree.tag_configure("ingreso_tag", background="#E8F5E9", foreground="#1B5E20")
        style.configure("Egreso.TReeview", background="#FFEBEE", foreground="#B71C1C") 
        self.tree.tag_configure("egreso_tag", background="#FFEBEE", foreground="#B71C1C")

    # --- WIDGETS DE LA INTERFAZ ---
    def create_widgets(self):
        """Define la estructura de la interfaz (Formulario y Tabla/Gráfico)."""
        
        main_frame = ttk.Frame(self, padding="10")
        main_frame.pack(fill="both", expand=True)

        # 1. Panel de Formulario (Izquierda)
        form_frame = ttk.LabelFrame(main_frame, text="Formulario de Registro", padding="15")
        form_frame.pack(side="left", fill="y", padx=10, pady=5)
        
        # Botón para volver y Botón de Configuración
        top_button_frame = ttk.Frame(form_frame)
        top_button_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        
        back_button = tk.Button(top_button_frame, 
                                text="← Volver", 
                                command=self.on_close,
                                bg='#FFDDDD', 
                                fg='#B71C1C', 
                                activebackground='#FFAAAA', 
                                font=('Arial', 8, 'bold'),
                                relief='flat',
                                bd=1,
                                width=10) 
        back_button.pack(side="left", padx=5)
        
        settings_button = tk.Button(top_button_frame, 
                                 text="⚙️ Configuración", 
                                 command=self.open_settings_window, 
                                 bg='#E0FFE0', 
                                 fg='black', 
                                 activebackground='#CCFFCC', 
                                 font=('Arial', 8, 'bold'),
                                 relief='flat',
                                 bd=1,
                                 width=15) 
        settings_button.pack(side="right", padx=5)


        self.current_id = tk.StringVar(value="Automático")
        self.asistencia_var = tk.StringVar(value="si")
        self.tipo_var = tk.StringVar(value="ingreso")
        self.fecha_var = tk.StringVar(value=datetime.now().strftime("%d-%m-%Y"))
        self.dia_var = tk.StringVar(value="N/A")
        self.monto_ingreso_var = tk.DoubleVar(value=0.0)
        self.monto_egreso_var = tk.DoubleVar(value=0.0)
        
        # El formulario principal comienza en la fila 1
        row = 1
        
        ttk.Label(form_frame, text="ID:").grid(row=row, column=0, sticky="w", pady=5)
        ttk.Label(form_frame, textvariable=self.current_id, font=('Arial', 10, 'bold')).grid(row=row, column=1, sticky="w", pady=5)

        row += 1
        ttk.Label(form_frame, text="Asistencia:").grid(row=row, column=0, sticky="w", pady=5)
        asistencia_cb = ttk.Combobox(form_frame, textvariable=self.asistencia_var, values=["si", "no"], state="readonly", width=17)
        asistencia_cb.grid(row=row, column=1, sticky="ew", pady=5)

        row += 1
        ttk.Label(form_frame, text="Tipo:").grid(row=row, column=0, sticky="w", pady=5)
        tipo_cb = ttk.Combobox(form_frame, textvariable=self.tipo_var, values=["ingreso", "egreso"], state="readonly", width=17)
        tipo_cb.grid(row=row, column=1, sticky="ew", pady=5)
        self.tipo_var.trace_add("write", lambda *args: self.update_monto_fields_state())

        row += 1
        ttk.Label(form_frame, text="Fecha (dd-mm-aaaa):").grid(row=row, column=0, sticky="w", pady=5)
        self.fecha_entry = ttk.Entry(form_frame, textvariable=self.fecha_var, width=20)
        self.fecha_entry.grid(row=row, column=1, sticky="ew", pady=5)
        self.fecha_entry.bind('<KeyRelease>', lambda event: self.update_day()) 

        row += 1
        ttk.Label(form_frame, text="Día:").grid(row=row, column=0, sticky="w", pady=5)
        ttk.Label(form_frame, textvariable=self.dia_var, font=('Arial', 10, 'italic')).grid(row=row, column=1, sticky="w", pady=5)
        self.update_day() 

        row += 1
        # Etiquetas de Monto simplificadas
        ttk.Label(form_frame, text="Monto Ingreso:").grid(row=row, column=0, sticky="w", pady=5)
        self.monto_ingreso_entry = ttk.Entry(form_frame, textvariable=self.monto_ingreso_var, width=20)
        self.monto_ingreso_entry.grid(row=row, column=1, sticky="ew", pady=5)

        row += 1
        ttk.Label(form_frame, text="Monto Egreso:").grid(row=row, column=0, sticky="w", pady=5)
        self.monto_egreso_entry = ttk.Entry(form_frame, textvariable=self.monto_egreso_var, width=20)
        self.monto_egreso_entry.grid(row=row, column=1, sticky="ew", pady=5)
        
        self.update_monto_fields_state()
        
        # Botones de Acción
        button_frame = ttk.Frame(form_frame, padding="5")
        row += 1
        button_frame.grid(row=row, column=0, columnspan=2, pady=10)
        
        ttk.Button(button_frame, text="Guardar Registro", command=self.save_record).pack(side="left", padx=5, pady=5, fill="x")
        ttk.Button(button_frame, text="Modificar Registro", command=self.modify_record).pack(side="left", padx=5, pady=5, fill="x")
        
        # Botones de Consulta
        query_frame = ttk.Frame(form_frame, padding="5")
        row += 1
        query_frame.grid(row=row, column=0, columnspan=2, pady=5)
        
        ttk.Label(query_frame, text="Buscar por Fecha:").pack(side="left", padx=5)
        self.search_date_entry = ttk.Entry(query_frame, width=12)
        self.search_date_entry.pack(side="left", padx=5)
        ttk.Button(query_frame, text="Buscar", command=self.search_by_date).pack(side="left", padx=5)
        
        row += 1
        ttk.Button(form_frame, text="Ver SOLO INGRESOS", command=self.view_income_records).grid(row=row, column=0, columnspan=2, pady=10, sticky="ew")
        
        row += 1
        ttk.Button(form_frame, text="Ver TODOS los Registros", command=self.load_records).grid(row=row, column=0, columnspan=2, pady=5, sticky="ew")
        
        # BOTÓN PARA IMPRIMIR
        row += 1
        ttk.Button(form_frame, text="🖨️ Imprimir Registros Mensuales", command=self.open_print_window).grid(row=row, column=0, columnspan=2, pady=15, sticky="ew")
        
        # BOTÓN para ocultar/mostrar la tabla/gráfico
        row += 1
        ttk.Button(form_frame, textvariable=self.toggle_button_text, command=self.toggle_records_frame).grid(row=row, column=0, columnspan=2, pady=5, sticky="ew")


        # 2. Panel de Tabla y Resumen (Derecha)
        
        # Panel que contiene la Tabla y el Resumen (visible por defecto)
        self.right_panel = ttk.Frame(main_frame)
        self.right_panel.pack(side="right", fill="both", expand=True, padx=10, pady=5)
        
        # Panel que contiene el Gráfico (inicialmente oculto)
        self.chart_frame = ttk.Frame(main_frame, padding="10")
        
        # Frame de la Tabla
        table_frame = ttk.LabelFrame(self.right_panel, text="Registros Actuales", padding="5")
        table_frame.pack(fill="both", expand=True) 

        # Configuración del Treeview (Tabla) - Se usan los títulos genéricos que se actualizan dinámicamente
        self.tree = ttk.Treeview(table_frame, columns=("ID", "Fecha", "Día", "Asistencia", "Tipo", "Ingreso", "Egreso"), show="headings")
        
        self.tree.heading("ID", text="ID", anchor="center")
        self.tree.column("ID", width=30, anchor="center")
        self.tree.heading("Fecha", text="Fecha", anchor="center")
        self.tree.column("Fecha", width=70, anchor="center")
        self.tree.heading("Día", text="Día", anchor="center")
        self.tree.column("Día", width=60, anchor="center")
        self.tree.heading("Asistencia", text="Asistencia", anchor="center")
        self.tree.column("Asistencia", width=60, anchor="center")
        self.tree.heading("Tipo", text="Tipo", anchor="center")
        self.tree.column("Tipo", width=50, anchor="center")
        # Los títulos de monto se configuran dinámicamente
        self.tree.heading("Ingreso", text=f"Monto Ingreso ({self.currency_symbol.upper()})", anchor="e")
        self.tree.column("Ingreso", width=120, anchor="e")
        self.tree.heading("Egreso", text=f"Monto Egreso ({self.currency_symbol.upper()})", anchor="e")
        self.tree.column("Egreso", width=120, anchor="e")

        self.tree.pack(fill="both", expand=True)

        # Scrollbar para la tabla
        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        vsb.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=vsb.set)
        
        self.tree.bind('<<TreeviewSelect>>', self.select_record)
        
        # 3. Panel de Resumen (Debajo de la Tabla)
        summary_frame = ttk.Frame(self.right_panel, padding="10")
        summary_frame.pack(fill="x", pady=(10, 0))
        
        ttk.Label(summary_frame, text="Total Ingresos:").pack(side="left", padx=5)
        self.label_ingresos = ttk.Label(summary_frame, 
                                        textvariable=self.total_ingresos_var, 
                                        font=('Arial', 12, 'bold'),
                                        foreground="#1B5E20")
        self.label_ingresos.pack(side="left", padx=15)
        
        ttk.Label(summary_frame, text="| Total Egresos:").pack(side="left", padx=5)
        self.label_egresos = ttk.Label(summary_frame, 
                                        textvariable=self.total_egresos_var, 
                                        font=('Arial', 12, 'bold'),
                                        foreground="#B71C1C")
        self.label_egresos.pack(side="left", padx=15)
        
        ttk.Label(summary_frame, text="| Total Neto:").pack(side="left", padx=5) 
        self.label_saldo = ttk.Label(summary_frame, 
                                     textvariable=self.saldo_var, 
                                     font=('Arial', 12, 'bold'))
        self.label_saldo.pack(side="left", padx=15)


    # --- LÓGICA DE LA APLICACIÓN ---
    def calculate_and_display_totals(self, records_data=None):
        """
        Calcula la suma de ingresos, egresos y el saldo total, 
        actualiza las etiquetas, y filtra por el usuario actual si no se pasan datos.
        """
        
        if records_data is None:
            # Filtrar por el usuario actual
            records_data = self.db.fetch_all_for_calculations(self.current_user)
        
        total_ingresos = 0.0
        total_egresos = 0.0
        
        for ingreso, egreso in records_data:
            total_ingresos += ingreso
            total_egresos += egreso
            
        saldo = total_ingresos - total_egresos
        
        # Usar el self.currency_symbol para el formato
        self.total_ingresos_var.set(f"{self.currency_symbol} {total_ingresos:,.2f}")
        self.total_egresos_var.set(f"{self.currency_symbol} {total_egresos:,.2f}")
        self.saldo_var.set(f"{self.currency_symbol} {saldo:,.2f}")
        
        if saldo > 0:
            self.label_saldo.config(foreground="#00695C") 
        elif saldo < 0:
            self.label_saldo.config(foreground="#D32F2F") 
        else:
            self.label_saldo.config(foreground="black") 

    # FUNCIÓN MODIFICADA: Ocultar/Mostrar con integración del Gráfico
    def toggle_records_frame(self):
        """Oculta o muestra el panel de registros actuales (derecho) o el gráfico."""
        if self.records_visible.get():
            # Ocultar Tabla y Mostrar Gráfico
            self.right_panel.pack_forget()
            self.records_visible.set(False)
            self.toggle_button_text.set("Mostrar Tabla de Registros")
            
            # NUEVO: Mostrar el Gráfico
            if MATPLOTLIB_ENABLED and TKAGG_ENABLED:
                self.chart_frame.pack(side="right", fill="both", expand=True, padx=10, pady=5)
                self.show_monthly_chart() # Llamar a la función para dibujar el gráfico
            else:
                 messagebox.showwarning("Gráfico No Disponible", "Matplotlib o el backend de Tkinter no están configurados. Instale las librerías necesarias.")
        else:
            # Mostrar Tabla y Ocultar Gráfico
            if MATPLOTLIB_ENABLED and TKAGG_ENABLED:
                 # Limpiar el frame del gráfico antes de ocultar
                 for widget in self.chart_frame.winfo_children():
                     widget.destroy()
                 self.chart_frame.pack_forget() 
            
            self.right_panel.pack(side="right", fill="both", expand=True, padx=10, pady=5)
            self.records_visible.set(True)
            self.toggle_button_text.set("Ocultar Tabla de Registros")

    # FUNCIÓN MODIFICADA: Genera y muestra el gráfico circular del mes actual, filtrando por usuario.
    def show_monthly_chart(self):
        """Calcula los totales del mes actual y genera el gráfico circular para mostrar en el chart_frame."""
        
        # 1. Limpiar el frame antes de dibujar un nuevo gráfico
        for widget in self.chart_frame.winfo_children():
            widget.destroy()
        
        if not MATPLOTLIB_ENABLED or not TKAGG_ENABLED:
            ttk.Label(self.chart_frame, text="Gráfico no disponible. Instale Matplotlib y el backend FigureCanvasTkAgg.").pack(pady=50)
            return

        # 2. Obtener datos del mes actual, filtrado por usuario
        current_date = datetime.now()
        month_num = current_date.month
        year = current_date.year
        
        # Usar el locale para obtener el nombre del mes
        try:
            month_name = current_date.strftime("%B").capitalize()
        except Exception:
            month_name = calendar.month_name[month_num].capitalize()
        
        records = self.db.fetch_by_month(month_num, year, self.current_user) # Filtrar por usuario
        
        total_ingresos = sum(rec[5] for rec in records)
        total_egresos = sum(rec[6] for rec in records)
        
        # 3. Verificar si hay datos
        if total_ingresos + total_egresos == 0:
            ttk.Label(self.chart_frame, 
                      text=f"No hay registros de Ingresos/Egresos para {month_name} de {year} para su usuario.",
                      font=('Arial', 12)).pack(padx=20, pady=50)
            return

        # 4. Preparar y dibujar el gráfico 
        labels = ['Ingresos', 'Egresos']
        sizes = [total_ingresos, total_egresos]
        colors_pie = ['#006400', '#FF0000'] # Verde oscuro y Rojo
        
        # Filtrar solo valores > 0 (para evitar errores si solo hay uno)
        filtered_labels = [labels[i] for i, size in enumerate(sizes) if size > 0]
        filtered_sizes = [size for size in sizes if size > 0]
        filtered_colors = [colors_pie[i] for i, size in enumerate(sizes) if size > 0]
        
        # Crear la figura (tamaño 4x4 pulgadas)
        fig = plt.figure(figsize=(4, 4), dpi=100) 
        ax = fig.add_subplot(111)

        ax.pie(filtered_sizes, 
               labels=filtered_labels, 
               autopct='%1.1f%%', 
               startangle=90, 
               colors=filtered_colors, 
               wedgeprops={'edgecolor': 'black', 'linewidth': 0.5},
               textprops={'fontsize': 10}) 

        ax.set_title(f"Distribución Mensual ({month_name} {year})", fontsize=10) 
        ax.axis('equal') # Asegura que el gráfico sea un círculo
        
        # 5. Integrar con Tkinter usando FigureCanvasTkAgg
        canvas = FigureCanvasTkAgg(fig, master=self.chart_frame) 
        canvas_widget = canvas.get_tk_widget()
        canvas_widget.pack(fill='both', expand=True, padx=5, pady=5)
        canvas.draw()
        
        # 6. Mostrar resumen de totales debajo del gráfico
        summary_frame = ttk.LabelFrame(self.chart_frame, text="Resumen del Mes", padding="5")
        summary_frame.pack(fill="x", pady=(10, 0))
        
        # Usar el self.currency_symbol para el formato
        saldo_neto = total_ingresos - total_egresos
        neto_color = '#00695C' if saldo_neto >= 0 else '#D32F2F'
        
        ttk.Label(summary_frame, text=f"Total Ingresos: {self.currency_symbol} {total_ingresos:,.2f}", 
                  font=('Arial', 10, 'bold'), foreground="#006400").pack(side="left", padx=10)
        
        ttk.Label(summary_frame, text=f"Neto: {self.currency_symbol} {saldo_neto:,.2f}", 
                  font=('Arial', 10, 'bold'), foreground=neto_color).pack(side="left", padx=10)
                  
        ttk.Label(summary_frame, text=f"Total Egresos: {self.currency_symbol} {total_egresos:,.2f}", 
                  font=('Arial', 10, 'bold'), foreground="#FF0000").pack(side="right", padx=10)
        
        plt.close(fig) # Liberar la memoria de Matplotlib


    def update_day(self):
        """Calcula y actualiza el día de la semana basado en la fecha."""
        date_str = self.fecha_var.get()
        if len(date_str) == 10:
            try:
                date_obj = datetime.strptime(date_str, "%d-%m-%Y")
                day_name = date_obj.strftime("%A").capitalize()
                self.dia_var.set(day_name)
            except ValueError:
                self.dia_var.set("Formato Inválido")
        else:
            self.dia_var.set("dd-mm-aaaa")

    def update_monto_fields_state(self):
        """Habilita o deshabilita los campos de monto según el tipo (ingreso/egreso)."""
        current_type = self.tipo_var.get()
        if current_type == "ingreso":
            self.monto_ingreso_entry.config(state='normal')
            self.monto_egreso_entry.config(state='disabled')
            self.monto_egreso_var.set(0.0)
        elif current_type == "egreso":
            self.monto_ingreso_entry.config(state='disabled')
            self.monto_egreso_entry.config(state='normal')
            self.monto_ingreso_var.set(0.0)
        else:
            self.monto_ingreso_entry.config(state='normal')
            self.monto_egreso_entry.config(state='normal')
            
    def get_clean_data(self):
        """Valida y limpia los datos del formulario."""
        try:
            fecha = self.fecha_var.get()
            dia = self.dia_var.get()
            asistencia = self.asistencia_var.get()
            tipo = self.tipo_var.get()
            
            datetime.strptime(fecha, "%d-%m-%Y")
            if dia == "Formato Inválido" or dia == "dd-mm-aaaa":
                raise ValueError("Fecha no válida o formato incorrecto (dd-mm-aaaa).")
            
            monto_i = float(self.monto_ingreso_var.get() or 0.0)
            monto_e = float(self.monto_egreso_var.get() or 0.0)
            
            if tipo == "ingreso" and monto_e != 0: monto_e = 0.0
            if tipo == "egreso" and monto_i != 0: monto_i = 0.0
            
            # Validación de montos
            if tipo == "ingreso" and monto_i <= 0:
                raise ValueError("Debe ingresar un monto de ingreso válido (> 0).")
            if tipo == "egreso" and monto_e <= 0:
                raise ValueError("Debe ingresar un monto de egreso válido (> 0).")

            return (fecha, dia, asistencia, tipo, monto_i, monto_e)
        
        except ValueError as e:
            messagebox.showerror("Error de Validación", f"Error en los datos: {e}")
            return None

    def clear_form(self):
        """Limpia el formulario y restablece los valores predeterminados."""
        self.current_id.set("Automático")
        self.fecha_var.set(datetime.now().strftime("%d-%m-%Y"))
        self.asistencia_var.set("si")
        self.tipo_var.set("ingreso")
        self.monto_ingreso_var.set(0.0)
        self.monto_egreso_var.set(0.0)
        self.update_day()
        self.update_monto_fields_state()

    def load_records(self):
        """Carga todos los registros del usuario actual en la tabla y aplica color. También actualiza totales."""
        self.tree.delete(*self.tree.get_children())
        records = self.db.fetch_all(self.current_user) # FILTRAR POR USUARIO
        
        calculation_data = []

        for rec in records:
            # Los campos son: id, fecha, dia, asistencia, tipo, monto_i, monto_e, username
            tipo = rec[4] 
            monto_i = rec[5]
            monto_e = rec[6]
            
            tag = "ingreso_tag" if tipo == "ingreso" else "egreso_tag"

            display_rec = list(rec[:-1]) # Excluir el campo 'username' para la visualización
            # Usar el self.currency_symbol para el formato
            display_rec[5] = f"{self.currency_symbol} {monto_i:,.2f}"
            display_rec[6] = f"{self.currency_symbol} {monto_e:,.2f}"
            
            self.tree.insert("", "end", values=display_rec, tags=(tag,))
            
            calculation_data.append((monto_i, monto_e))

        self.clear_form()
        # Se calcula el total con los datos de *todos* los registros del usuario
        self.calculate_and_display_totals(self.db.fetch_all_for_calculations(self.current_user))


    def view_income_records(self):
        """Carga solo los registros de 'ingreso' del usuario actual en la tabla y aplica color."""
        self.tree.delete(*self.tree.get_children())
        records = self.db.fetch_income_records(self.current_user) # FILTRAR POR USUARIO
        
        search_calculation_data = []
        for rec in records:
            tag = "ingreso_tag" 
            display_rec = list(rec[:-1]) # Excluir el campo 'username' para la visualización
            monto_i = rec[5]
            monto_e = rec[6]
            # Usar el self.currency_symbol para el formato
            display_rec[5] = f"{self.currency_symbol} {monto_i:,.2f}"
            display_rec[6] = f"{self.currency_symbol} {monto_e:,.2f}"
            self.tree.insert("", "end", values=display_rec, tags=(tag,))
            
            search_calculation_data.append((monto_i, monto_e))
            
        messagebox.showinfo("Consulta", "Mostrando solo los registros de TIPO: Ingreso del usuario actual.")
        self.clear_form()
        # Mostrar totales calculados solo con los resultados de la búsqueda
        self.calculate_and_display_totals(search_calculation_data) 
        
    def save_record(self):
        """Guarda un nuevo registro en la base de datos, asociándolo al usuario actual."""
        data = self.get_clean_data()
        if data:
            try:
                # Insertar el registro con el nombre de usuario
                self.db.insert_record(self.current_user, *data)
                messagebox.showinfo("Éxito", "Registro guardado exitosamente.")
                self.load_records() 
            except Exception as e:
                messagebox.showerror("Error DB", f"No se pudo guardar el registro: {e}")

    def search_by_date(self):
        """Busca registros por la fecha ingresada y usuario actual en el campo de búsqueda y aplica color."""
        search_date = self.search_date_entry.get()
        if not search_date:
            messagebox.showwarning("Búsqueda", "Por favor, ingrese una fecha (dd-mm-aaaa) para buscar.")
            return

        try:
            datetime.strptime(search_date, "%d-%m-%Y")
        except ValueError:
            messagebox.showerror("Error de Formato", "El formato de fecha de búsqueda debe ser dd-mm-aaaa.")
            return

        self.tree.delete(*self.tree.get_children())
        records = self.db.fetch_by_date(search_date, self.current_user) # FILTRAR POR USUARIO
        
        search_calculation_data = []

        if records:
            for rec in records:
                tipo = rec[4] 
                monto_i = rec[5]
                monto_e = rec[6]
                
                tag = "ingreso_tag" if tipo == "ingreso" else "egreso_tag"
                
                display_rec = list(rec[:-1]) # Excluir el campo 'username' para la visualización
                # Usar el self.currency_symbol para el formato
                display_rec[5] = f"{self.currency_symbol} {monto_i:,.2f}"
                display_rec[6] = f"{self.currency_symbol} {monto_e:,.2f}"
                
                self.tree.insert("", "end", values=display_rec, tags=(tag,))
                search_calculation_data.append((monto_i, monto_e))
                
            messagebox.showinfo("Búsqueda Exitosa", f"Se encontraron {len(records)} registros para la fecha {search_date} (solo su usuario).")
            # Se muestran los totales calculados solo con los resultados de la búsqueda
            self.calculate_and_display_totals(search_calculation_data) 
        else:
            messagebox.showinfo("Sin Resultados", f"No se encontraron registros para la fecha {search_date} (para su usuario).")
            # Mostrar totales vacíos si no hay resultados
            self.total_ingresos_var.set(f"{self.currency_symbol} {0.00:,.2f}")
            self.total_egresos_var.set(f"{self.currency_symbol} {0.00:,.2f}")
            self.saldo_var.set(f"{self.currency_symbol} {0.00:,.2f}")
            self.label_saldo.config(foreground="black")
        
        self.search_date_entry.delete(0, tk.END)

    def select_record(self, event):
        """Llena el formulario con los datos del registro seleccionado en la tabla."""
        selected_item = self.tree.focus()
        if selected_item:
            values = self.tree.item(selected_item, 'values')
            if values:
                self.current_id.set(values[0])
                self.fecha_var.set(values[1])
                self.update_day() 
                self.asistencia_var.set(values[3])
                self.tipo_var.set(values[4])
                
                # Limpiar el formato de moneda para convertir a float
                monto_i_str = values[5].replace(self.currency_symbol, '').replace(',', '').strip()
                monto_e_str = values[6].replace(self.currency_symbol, '').replace(',', '').strip()

                try:
                    self.monto_ingreso_var.set(float(monto_i_str))
                except ValueError:
                    self.monto_ingreso_var.set(0.0)

                try:
                    self.monto_egreso_var.set(float(monto_e_str))
                except ValueError:
                    self.monto_egreso_var.set(0.0)
                    
                self.update_monto_fields_state() 

    def modify_record(self):
        """Modifica el registro seleccionado con los datos actuales del formulario, asegurando que pertenezca al usuario."""
        record_id = self.current_id.get()
        if record_id == "Automático" or not record_id.isdigit():
            messagebox.showwarning("Modificar", "Por favor, seleccione un registro de la tabla para modificar.")
            return
            
        data = self.get_clean_data()
        if data:
            try:
                # Modificar el registro con el ID y filtrado por usuario
                self.db.update_record(int(record_id), self.current_user, *data)
                messagebox.showinfo("Éxito", f"Registro ID {record_id} modificado exitosamente.")
                self.load_records() 
            except Exception as e:
                messagebox.showerror("Error DB", f"No se pudo modificar el registro: {e}")
                
    def open_print_window(self):
        """Abre la ventana para seleccionar el mes y año a imprimir."""
        # PASAR EL USUARIO Y EL CONFIG_MANAGER
        PrintWindow(self, self.db, self.current_user, self.config_manager) 





        
# ----------------------------------------------------------------------
# --- CLASE DE VENTANA DE IMPRESIÓN (PrintWindow) ---
# ----------------------------------------------------------------------
class PrintWindow(tk.Toplevel):
    """Ventana para seleccionar el mes y año e iniciar la impresión de un reporte."""
    def __init__(self, master, db, current_user, config_manager): # ACEPTAR config_manager
        super().__init__(master)
        self.title("Imprimir Reporte Mensual (PDF)")
        self.geometry("300x200")
        self.resizable(False, False)
        self.db = db
        self.current_user = current_user 
        self.config_manager = config_manager # NUEVO
        self.currency_symbol = self.config_manager.get_currency_symbol() # NUEVO
        
        self.month_names = [calendar.month_name[i].capitalize() for i in range(1, 13)]
        
        # Obtener años disponibles SÓLO para el usuario actual
        self.available_years = self.db.get_available_years(self.current_user) 

        # Establecer valores iniciales
        current_month = datetime.now().month
        current_year = str(datetime.now().year)
        
        self.selected_month = tk.StringVar(value=self.month_names[current_month - 1])
        # Asegurarse de que el año actual esté en las opciones
        if current_year not in self.available_years:
            self.available_years.insert(0, current_year)
            
        self.selected_year = tk.StringVar(value=current_year if current_year in self.available_years else self.available_years[0])
        
        self.create_widgets()
        
    def create_widgets(self):
        """Crea los elementos de la interfaz de la ventana de impresión."""
        main_frame = ttk.Frame(self, padding="20")
        main_frame.pack(expand=True, fill="both")

        # Selector de Mes
        ttk.Label(main_frame, text="Seleccione el Mes:").grid(row=0, column=0, sticky="w", pady=10)
        month_cb = ttk.Combobox(main_frame, textvariable=self.selected_month, 
                                values=self.month_names, state="readonly", width=15)
        month_cb.grid(row=0, column=1, sticky="ew", padx=10)

        # Selector de Año
        ttk.Label(main_frame, text="Seleccione el Año:").grid(row=1, column=0, sticky="w", pady=10)
        year_cb = ttk.Combobox(main_frame, textvariable=self.selected_year, 
                                values=self.available_years, state="readonly", width=15)
        year_cb.grid(row=1, column=1, sticky="ew", padx=10)

        # Botón de Impresión
        ttk.Button(main_frame, text="Generar PDF Reporte", command=self.generate_print_report).grid(row=2, column=0, columnspan=2, pady=20, sticky="ew")

    def open_pdf_file(self, file_path):
        """Abre el archivo PDF generado en el visor predeterminado del sistema (Cross-Platform)."""
        if os.path.exists(file_path):
            try:
                if sys.platform.startswith('darwin'): # macOS
                    subprocess.run(['open', file_path], check=True)
                elif sys.platform.startswith('win32'): # Windows
                    os.startfile(file_path) 
                else: # Linux/other Unix-like systems
                    subprocess.run(['xdg-open', file_path], check=True)
            except Exception as e:
                messagebox.showwarning("Advertencia", 
                                       f"El PDF se generó, pero no se pudo abrir automáticamente. Por favor, ábralo manualmente. Error: {e}")
        else:
            messagebox.showerror("Error", 
                                 f"Error interno: El archivo {file_path} no fue encontrado después de la generación.")

    # FUNCIÓN para crear el gráfico (más pequeño) para el PDF
    def create_pie_chart(self, total_ingresos, total_egresos, chart_filename="pie_chart_temp.png"):
        """Genera un gráfico circular más pequeño de Ingresos vs Egresos y lo guarda como PNG."""
        
        if total_ingresos + total_egresos == 0:
            return None
            
        try:
            # 1. Preparar datos
            labels = ['Ingresos', 'Egresos']
            sizes = [total_ingresos, total_egresos]
            colors_pie = ['#006400', '#FF0000'] # Verde oscuro y Rojo
            
            # Filtrar solo valores > 0
            filtered_labels = [labels[i] for i, size in enumerate(sizes) if size > 0]
            filtered_sizes = [size for size in sizes if size > 0]
            filtered_colors = [colors_pie[i] for i, size in enumerate(sizes) if size > 0]
            
            if len(filtered_sizes) == 0:
                return None
            
            # 2. Crear el gráfico con figsize=(3, 3) para que sea más pequeño
            fig, ax = plt.subplots(figsize=(3, 3)) 
            
            ax.pie(filtered_sizes, 
                   labels=filtered_labels, 
                   autopct='%1.1f%%', 
                   startangle=90, 
                   colors=filtered_colors, 
                   wedgeprops={'edgecolor': 'black', 'linewidth': 0.5},
                   textprops={'fontsize': 8}) 

            ax.set_title("Distribución Ingresos vs Egresos", fontsize=8) 
            ax.axis('equal')  

            # 3. Guardar el gráfico
            plt.savefig(chart_filename, dpi=100, bbox_inches='tight', transparent=True)
            plt.close(fig) 
            
            return chart_filename
            
        except Exception as e:
            print(f"Error al crear el gráfico con Matplotlib para PDF: {e}") 
            return None


    # FUNCIÓN MODIFICADA: Incluye filtro por usuario para obtener registros y usa el símbolo de moneda
    def generate_print_report(self):
        """
        Genera el reporte en formato PDF usando ReportLab, incluye el gráfico circular 
        más pequeño y lo abre automáticamente. Filtrando por el usuario actual y usando la moneda configurada.
        """
        if not PDF_ENABLED:
            messagebox.showerror("Error de Impresión", 
                                 "La librería 'reportlab' no está instalada.\n"
                                 "Por favor, instale con: pip install reportlab")
            return
            
        chart_file = None 
        
        try:
            # 1. Obtener datos seleccionados
            month_name = self.selected_month.get()
            month_num = self.month_names.index(month_name) + 1
            year = int(self.selected_year.get())
            
            # 2. Obtener registros de la base de datos FILTRADO POR USUARIO
            records = self.db.fetch_by_month(month_num, year, self.current_user)
            
            if not records:
                messagebox.showinfo("Reporte Vacío", f"No se encontraron registros para {month_name} de {year} para el usuario: {self.current_user}.")
                return

            # 3. Preparar los datos para la tabla de PDF
            
            # Usar el símbolo de moneda configurado en el encabezado
            data = [
                ['ID', 'FECHA', 'DÍA', 'ASISTENCIA', 'TIPO', f'INGRESO ({self.currency_symbol.upper()})', f'EGRESO ({self.currency_symbol.upper()})']
            ]
            
            total_ingresos = 0.0
            total_egresos = 0.0

            for rec in records:
                # Los campos son: id, fecha, dia, asistencia, tipo, monto_i, monto_e, username
                monto_i = rec[5]
                monto_e = rec[6]
                
                total_ingresos += monto_i
                total_egresos += monto_e
                
                formatted_i = f"{monto_i:,.2f}"
                formatted_e = f"{monto_e:,.2f}"
                
                data.append([
                    str(rec[0]),  
                    rec[1],       
                    rec[2].capitalize(),       
                    rec[3].capitalize(),       
                    rec[4].capitalize(), 
                    formatted_i,  
                    formatted_e   
                ])
                
            saldo_neto = total_ingresos - total_egresos

            file_name = f"Reporte_Mensual_{self.current_user}_{year}_{month_num:02d}.pdf" # Nombre de archivo incluye usuario
            
            # 4. Configuración y Creación del PDF
            doc = SimpleDocTemplate(file_name, pagesize=letter)
            styles = getSampleStyleSheet()
            story = [] 

            # Título del Reporte
            title_text = f"REPORTE DE REGISTROS FINANCIEROS MENSUALES ({self.current_user.upper()}): {month_name.upper()} DE {year}"
            story.append(Paragraph(title_text, styles['h2']))
            story.append(Spacer(1, 0.25 * inch))

            # Crear la Tabla y Aplicar Estilos
            table = Table(data, colWidths=[0.5*inch, 0.8*inch, 0.8*inch, 1*inch, 0.8*inch, 1.2*inch, 1.2*inch])
            
            table_style = TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#00695C')), 
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke), 
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'), 
                ('ALIGN', (5, 1), (-1, -1), 'RIGHT'), 
                ('ALIGN', (6, 1), (-1, -1), 'RIGHT'), 
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), 
                ('FONTSIZE', (0, 0), (-1, 0), 9), 
                ('GRID', (0, 0), (-1, -1), 0.5, colors.black), 
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ])
            
            # Aplicar colores a las filas de datos
            for i, rec in enumerate(records):
                row_index = i + 1
                tipo = rec[4]
                if tipo == 'ingreso':
                    table_style.add('BACKGROUND', (0, row_index), (-1, row_index), colors.HexColor('#E8F5E9')) 
                elif tipo == 'egreso':
                    table_style.add('BACKGROUND', (0, row_index), (-1, row_index), colors.HexColor('#FFEBEE')) 

            table.setStyle(table_style)
            story.append(table)
            story.append(Spacer(1, 0.2 * inch)) 

            # --- Resumen de Totales y Saldo Neto ---
            styles_normal = styles['Normal']
            styles_bold = styles['h4']
            
            story.append(Paragraph(f"<b>RESUMEN MENSUAL</b>", styles_bold))
            # Usar el símbolo de moneda configurado
            story.append(Paragraph(f"Total Ingresos del Mes: <b>{self.currency_symbol} {total_ingresos:,.2f}</b>", styles_normal))
            story.append(Paragraph(f"Total Egresos del Mes: <b>{self.currency_symbol} {total_egresos:,.2f}</b>", styles_normal))
            
            # Lógica de color con códigos HEX
            if saldo_neto > 0:
                neto_color_hex = '#006400' 
            elif saldo_neto < 0:
                neto_color_hex = '#FF0000' 
            else:
                neto_color_hex = '#000000' 
            
            story.append(Spacer(1, 0.1 * inch)) 
            # Usar el símbolo de moneda configurado
            story.append(Paragraph(f"SALDO NETO: <font color='{neto_color_hex}'><b>{self.currency_symbol} {saldo_neto:,.2f}</b></font>", styles['h3']))
            story.append(Spacer(1, 0.2 * inch))

            # --- GRÁFICO CIRCULAR PEQUEÑO ---
            if MATPLOTLIB_ENABLED and (total_ingresos > 0 or total_egresos > 0):
                try:
                    story.append(Paragraph(f"<b>DISTRIBUCIÓN DE MOVIMIENTOS (Gráfico)</b>", styles['h4']))
                    chart_file = self.create_pie_chart(total_ingresos, total_egresos)
                    
                    if chart_file and os.path.exists(chart_file):
                        # Agregar imagen con dimensiones 3x3 pulgadas 
                        img = Image(chart_file, width=3*inch, height=3*inch) 
                        img.hAlign = 'CENTER'
                        story.append(img)
                    else:
                         story.append(Paragraph("<i>No se pudo generar el gráfico o no hay datos para graficar.</i>", styles['Normal']))

                except Exception as e:
                    story.append(Paragraph(f"<i>Error al incrustar el gráfico: {e}</i>", styles['Normal']))
                    
            # Construir el PDF
            doc.build(story)

            # 5. Mostrar mensaje de éxito y ABRIR el archivo
            messagebox.showinfo("Reporte PDF Generado", 
                                f"Reporte generado con éxito en el archivo:\n\n{file_name}\n\nSe abrirá automáticamente.")
            
            # Llamada a la función para abrir el PDF
            self.open_pdf_file(file_name)
                                    
        
        except Exception as e:
            # Mensaje de error más detallado en caso de fallo en ReportLab
            messagebox.showerror("Error de Creación de PDF", 
                                 f"Ocurrió un error al generar el PDF. Asegúrese de que las librerías estén instaladas:\n{e}")
        
        finally:
            # 6. LIMPIEZA: Eliminar el archivo de imagen temporal si existe
            if chart_file and os.path.exists(chart_file):
                try:
                    os.remove(chart_file)
                except Exception as e:
                    print(f"Advertencia: No se pudo eliminar el archivo temporal del gráfico: {e}")
            self.destroy() 


# -----------------  FIN DEL PROGRAMA ---------------- 

# --- INICIO DE LA APLICACIÓN ---
if __name__ == "__main__":
    app = AuthWindow()
    app.mainloop()
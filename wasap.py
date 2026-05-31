import os
import sys

def escanear_proyecto():
    print("=" * 60)
    print("🔍 AUDITORÍA DE ESTRUCTURA Y RUTAS - PLATAFORMA REDES")
    print("=" * 60)

    # 1. Detectar desde dónde se está ejecutando el script
    ruta_actual = os.getcwd()
    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    print(f"📍 Directorio de trabajo de la terminal (CWD): {ruta_actual}")
    print(f"📍 Ubicación real de este script: {script_dir}\n")

    # 2. Mapear rutas críticas esperadas
    backend_path = os.path.join(script_dir, 'backend')
    run_py_path = os.path.join(backend_path, 'run.py')
    templates_path = os.path.join(backend_path, 'templates')
    dashboard_html_path = os.path.join(templates_path, 'dashboard.html')

    errores = 0

    # 3. Validar Carpeta Backend
    print("--- [ Verificando Componentes del Backend ] ---")
    if os.path.exists(backend_path):
        print("✅ Carpeta 'backend' encontrada.")
    else:
        print("❌ ERROR: No se encuentra la carpeta 'backend' en esta raíz.")
        errores += 1

    # 4. Validar run.py
    if os.path.exists(run_py_path):
        print("✅ Archivo 'run.py' encontrado en su lugar.")
    else:
        print(f"❌ ERROR: 'run.py' debería estar en {run_py_path} pero no está.")
        errores += 1

    # 5. Validar Carpeta templates
    if os.path.exists(templates_path):
        print("✅ Carpeta 'templates' encontrada dentro de backend.")
    else:
        print(f"❌ ERROR: Falta la carpeta 'templates'. Debería estar en: {templates_path}")
        errores += 1

    # 6. Validar dashboard.html (El causante del TemplateNotFound)
    if os.path.exists(dashboard_html_path):
        print(f"✅ Archivo 'dashboard.html' encontrado ({os.path.getsize(dashboard_html_path)} bytes).")
    else:
        print(f"❌ ERROR: 'dashboard.html' NO ESTÁ en la carpeta correcta.")
        print(f"   Se buscó exactamente en: {dashboard_html_path}")
        
        # Intento de búsqueda de rescate por si se guardó en otro lado
        print("\n🔎 Buscando si 'dashboard.html' se guardó por error en otra subcarpeta...")
        encontrado_en = []
        for raiz, carpetas, archivos in os.walk(script_dir):
            if 'dashboard.html' in archivos:
                encontrado_en.append(os.path.join(raiz, 'dashboard.html'))
        
        if encontrado_en:
            print(f"   ⚠️ ¡Lo encontré extraviado en estas rutas alternativas! Muévelo a la carpeta templates correcta:")
            for path in encontrado_en:
                print(f"   👉 {path}")
        else:
            print("   ❌ No se encontró ningún archivo llamado 'dashboard.html' en todo el árbol del proyecto.")
        errores += 1

    print("\n" + "=" * 60)
    if errores == 0:
        print("🎉 ¡TODO PERFECTO EN LA ESTRUCTURA! El problema es meramente de ejecución.")
        print("👉 Corre el servidor ejecutando exactamente esto en tu terminal:")
        print(f"   cd {backend_path}")
        print("   python run.py")
    else:
        print(f"⚠️ SE ENCONTRARON {errores} LOGÍSTICAS MAL ESTRUCTURADAS.")
        print("Revisa los mensajes marcados con ❌ arriba para corregir la posición de tus archivos.")
    print("=" * 60)

if __name__ == '__main__':
    escanear_proyecto()
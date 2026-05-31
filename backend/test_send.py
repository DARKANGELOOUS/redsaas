import requests
import json

# URL local del endpoint publicitario de RedSaaS
URL_API = "http://localhost:5050/api/publicidad/enviar-chat"

# Mapeo de datos de prueba para la emision del mensaje estructurado
payload = {
    "usuario_id": "7224206234348132",  # PSID real registrado en tu base de datos
    "mensaje": "Inicia tu propio negocio con nuestro catalogo de extractos naturales. Descuentos de hasta el 40 por ciento.",
    "url_imagen": "https://images.unsplash.com/photo-1608571423902-eed4a5ad8108?q=80&w=600&auto=format&fit=crop"
}

headers = {
    "Content-Type": "application/json"
}

print("Iniciando peticion de prueba de envio publicitario masivo...")

try:
    response = requests.post(URL_API, data=json.dumps(payload), headers=headers)
    print(f"Estado HTTP de la respuesta: {response.status_code}")
    print("Respuesta de la API:")
    print(json.dumps(response.json(), indent=4, ensure_ascii=False))

except Exception as e:
    print(f"Error al conectar con el servidor local de RedSaaS: {str(e)}")
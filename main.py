
import cv2
import mediapipe as mp
import paho.mqtt.client as mqtt
import time
import math
import json
import uuid
from pathlib import Path

# =====================================
# CONFIGURACOES GERAIS
# =====================================

MODEL_PATH = Path(__file__).parent / "gesture_recognizer.task"
CONFIANCA_MINIMA = 0.80

# =====================================
# CONFIGURACOES MQTT
# =====================================

BROKER = "broker.hivemq.com"
PORTA = 1883
TOPICO = f"mesa-elevatoria/demo/{uuid.uuid4().hex}/telemetria"

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)


def on_connect(client, userdata, flags, reason_code, properties):

    if reason_code == 0:
        print("MQTT conectado!")
        print(f"Topico: {TOPICO}")
    else:
        print(f"Erro MQTT: {reason_code}")


client.on_connect = on_connect


def enviar_telemetria(gesto, confianca, geometrico):

    if not client.is_connected():
        return

    dados = {
        "modo": "demonstracao",
        "gesto": gesto,
        "confianca": round(confianca, 3),
        "polegar_geometrico": geometrico
    }

    payload = json.dumps(dados)

    client.publish(
        TOPICO,
        payload,
        qos=0,
        retain=False
    )

    print(f"Telemetria MQTT: {payload}")


# =====================================
# CONFIGURACOES DOS GESTOS
# =====================================

GESTOS = {
    "Thumb_Up": "SUBIR",
    "Thumb_Down": "DESCER",
    "Closed_Fist": "PARAR"
}

CORES = {
    "SUBIR": (0, 255, 0),
    "DESCER": (255, 150, 0),
    "PARAR": (0, 0, 255)
}

CONEXOES = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17)
]

# =====================================
# MEDIAPIPE
# =====================================

options = mp.tasks.vision.GestureRecognizerOptions(
    base_options=mp.tasks.BaseOptions(
        model_asset_path=str(MODEL_PATH)
    ),
    running_mode=mp.tasks.vision.RunningMode.VIDEO,
    num_hands=1,
    min_hand_detection_confidence=0.7,
    min_hand_presence_confidence=0.7,
    min_tracking_confidence=0.7
)

# =====================================
# RECONHECIMENTO GEOMETRICO
# =====================================

def calcular_angulo(a, b, c):

    ab = (a.x - b.x, a.y - b.y, a.z - b.z)
    cb = (c.x - b.x, c.y - b.y, c.z - b.z)

    produto = sum(x * y for x, y in zip(ab, cb))

    norma_ab = math.sqrt(sum(x * x for x in ab))
    norma_cb = math.sqrt(sum(x * x for x in cb))

    if norma_ab == 0 or norma_cb == 0:
        return 0

    coseno = produto / (norma_ab * norma_cb)
    coseno = max(-1, min(1, coseno))

    return math.degrees(math.acos(coseno))


def detectar_polegar(mundo, mao, largura, altura):

    polegar_estendido = calcular_angulo(
        mundo[2], mundo[3], mundo[4]
    ) > 145

    articulacoes = [
        (5, 6, 7),
        (9, 10, 11),
        (13, 14, 15),
        (17, 18, 19)
    ]

    dedos_fechados = 0

    for a, b, c in articulacoes:

        angulo = calcular_angulo(
            mundo[a], mundo[b], mundo[c]
        )

        if angulo < 135:
            dedos_fechados += 1

    dx = (mao[4].x - mao[2].x) * largura
    dy = (mao[4].y - mao[2].y) * altura

    comprimento = math.hypot(dx, dy)

    apontando_cima = (
        comprimento > 0
        and -dy > comprimento * 0.55
    )

    return (
        polegar_estendido
        and dedos_fechados == 4
        and apontando_cima
    )


# =====================================
# DESENHAR MAO
# =====================================

def desenhar_mao(frame, mao):

    altura, largura = frame.shape[:2]

    pontos = [
        (int(p.x * largura), int(p.y * altura))
        for p in mao
    ]

    for inicio, fim in CONEXOES:

        cv2.line(
            frame,
            pontos[inicio],
            pontos[fim],
            (0, 255, 0),
            2
        )

    for ponto in pontos:

        cv2.circle(
            frame, ponto, 5, (0, 0, 255), -1
        )


# =====================================
# PAINEL DE INFORMACOES
# =====================================

def desenhar_painel(frame, comando, gesto, confianca, metodo):

    frame = cv2.copyMakeBorder(
        frame,
        220, 0, 0, 0,
        cv2.BORDER_CONSTANT,
        value=(25, 25, 25)
    )

    conectado = client.is_connected()

    informacoes = [
        ("MESA ELEVATORIA - DEMO", (255, 255, 255)),

        (f"Simulacao: {comando}", CORES[comando]),

        (f"MediaPipe: {gesto}", (255, 255, 255)),

        (f"Confianca: {confianca:.1%}", (255, 255, 255)),

        (f"Metodo: {metodo}", (0, 255, 255)),

        (
            "MQTT: CONECTADO" if conectado
            else "MQTT: DESCONECTADO",

            (0, 255, 0) if conectado
            else (0, 0, 255)
        )
    ]

    for i, (texto, cor) in enumerate(informacoes):

        cv2.putText(
            frame,
            texto,
            (20, 30 + i * 33),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            cor,
            2
        )

    return frame


# =====================================
# PROGRAMA PRINCIPAL
# =====================================

def main():

    camera = cv2.VideoCapture(0)

    if not camera.isOpened():
        print("Erro ao abrir a camera.")
        return

    ultimo_timestamp = -1
    ultimo_envio = 0

    try:

        print("Conectando ao HiveMQ...")

        client.connect_async(BROKER, PORTA, 60)
        client.loop_start()

        with mp.tasks.vision.GestureRecognizer.create_from_options(options) as recognizer:

            while True:

                sucesso, frame = camera.read()

                if not sucesso:
                    break

                frame = cv2.flip(frame, 1)

                altura, largura = frame.shape[:2]

                rgb = cv2.cvtColor(
                    frame, cv2.COLOR_BGR2RGB
                )

                imagem = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=rgb
                )

                timestamp = max(
                    ultimo_timestamp + 1,
                    time.monotonic_ns() // 1000000
                )

                ultimo_timestamp = timestamp

                resultado = recognizer.recognize_for_video(
                    imagem, timestamp
                )

                comando = "PARAR"
                gesto = "Nenhum"
                confianca = 0.0
                metodo = "Nenhum"
                geometrico = False

                # Reconhecimento padrao
                if resultado.gestures and resultado.gestures[0]:

                    categoria = max(
                        resultado.gestures[0],
                        key=lambda c: c.score
                    )

                    gesto = categoria.category_name
                    confianca = categoria.score

                    if confianca >= CONFIANCA_MINIMA:

                        comando = GESTOS.get(gesto, "PARAR")
                        metodo = "MediaPipe"

                # Reconhecimento geometrico
                if resultado.hand_landmarks:

                    mao = resultado.hand_landmarks[0]

                    if resultado.hand_world_landmarks:

                        mundo = resultado.hand_world_landmarks[0]

                        geometrico = detectar_polegar(
                            mundo, mao, largura, altura
                        )

                        if geometrico:
                            comando = "SUBIR"
                            metodo = "Geometrico"

                    desenhar_mao(frame, mao)

                # Enviar dados de monitoramento
                agora = time.monotonic()

                if agora - ultimo_envio >= 1:

                    enviar_telemetria(
                        gesto,
                        confianca,
                        geometrico
                    )

                    ultimo_envio = agora

                # Exibir painel
                frame = desenhar_painel(
                    frame,
                    comando,
                    gesto,
                    confianca,
                    metodo
                )

                cv2.imshow("Mesa Elevatoria", frame)

                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

    finally:

        camera.release()
        cv2.destroyAllWindows()

        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()

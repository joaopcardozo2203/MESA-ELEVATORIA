
import paho.mqtt.client as mqtt
import json
import uuid

BROKER = "broker.hivemq.com"
PORTA = 1883
TOPICO = f"mesa-elevatoria/demo/{uuid.uuid4().hex}"


def on_connect(client, userdata, flags, reason_code, properties):

    if reason_code == 0:

        print("Conectado ao HiveMQ!")
        print(f"Topico: {TOPICO}")

        client.subscribe(TOPICO, qos=1)

    else:
        print(f"Erro: {reason_code}")
        client.disconnect()


def on_subscribe(client, userdata, mid, reason_codes, properties):

    mensagem = {
        "projeto": "Mesa Elevatoria",
        "modo": "demonstracao",
        "status": "Teste MQTT"
    }

    payload = json.dumps(mensagem)

    client.publish(TOPICO, payload, qos=1)

    print(f"Mensagem enviada: {payload}")


def on_message(client, userdata, msg):

    print(f"Mensagem recebida: {msg.payload.decode()}")
    print("Teste concluido com sucesso!")

    client.disconnect()


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.on_connect = on_connect
client.on_subscribe = on_subscribe
client.on_message = on_message

client.connect(BROKER, PORTA, 60)

client.loop_forever()

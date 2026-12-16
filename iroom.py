#!/usr/bin/python
# -*- coding: utf-8 -*-

from flask import Flask, url_for, session, render_template, Response, request, flash, redirect
import mysql.connector
import json
import time

app = Flask(__name__)
app.config.from_envvar('IROOM_SETTINGS', silent=True)

# Valores por defecto por si no se cargó la variable de entorno
app.config.setdefault('MYSQL_DATABASE_HOST', 'localhost')
app.config.setdefault('MYSQL_DATABASE_USER', 'adroom')
app.config.setdefault('MYSQL_DATABASE_PASSWORD', 'adminroom')
app.config.setdefault('MYSQL_DATABASE_DB', 'iroom')
app.config.setdefault('USERNAME', 'administrador')
app.config.setdefault('PASSWORD', 'admin')
app.secret_key = app.config.get('SECRET_KEY', 'admin')


def get_db():
    return mysql.connector.connect(
        host=app.config['MYSQL_DATABASE_HOST'],
        user=app.config['MYSQL_DATABASE_USER'],
        passwd=app.config['MYSQL_DATABASE_PASSWORD'],
        db=app.config['MYSQL_DATABASE_DB']
    )


def event_sensor():
    # Mapeo entre nombre en BD (inglés) y tipo esperado en sensors.html (español)
    sensores_map = [
        ('temperature', 'temperatura'),
        ('humidity', 'humedad'),
        ('light', 'luz'),
        ('sound', 'sonido'),
        ('motion', 'movimiento')
    ]
    last_val = [None, None, None, None, None]

    while True:
        try:
            conn = get_db()
            cursor = conn.cursor()
            for i, (db_name, html_type) in enumerate(sensores_map):
                cursor.execute(
                    "SELECT valor FROM sensors WHERE nombre=%s ORDER BY time DESC LIMIT 1",
                    (db_name,)
                )
                row = cursor.fetchone()
                if row is not None:
                    valor = int(row[0])
                    if valor != last_val[i]:
                        sensor = {"tipo": html_type, "valor": valor}
                        yield 'data: %s\n\n' % json.dumps(sensor)
                        last_val[i] = valor
            cursor.close()
            conn.close()
        except Exception as e:
            print("Error en SSE:", e)
        time.sleep(0.5)


@app.route('/update_sensor')
def sse_request():
    return Response(event_sensor(), mimetype='text/event-stream')


@app.route('/')
def main():
    return render_template('index.html')


@app.route('/sensors')
def sensors():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    return render_template('sensors.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        if request.form['username'] != app.config['USERNAME']:
            error = 'Invalid username'
        elif request.form['password'] != app.config['PASSWORD']:
            error = 'Invalid password'
        else:
            session['logged_in'] = True
            flash('Has entrado en la sesion')
            return redirect(url_for('sensors'))
    return render_template('login.html', error=error)


@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    flash('Has salido de la sesion')
    return redirect(url_for('main'))


@app.route('/iluminacion')
def iluminacion():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    return render_template('iluminacion.html')


@app.route('/setcolor', methods=['GET'])
def setcolor():
    if not session.get('logged_in'):
        return Response("No autorizado", status=401)

    color = request.args.get('color', '#000000')
    red = int(color[1:3], 16)
    green = int(color[3:5], 16)
    blue = int(color[5:7], 16)

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO sensors (nombre, valor) VALUES (%s, %s)", ('red', red))
    cursor.execute("INSERT INTO sensors (nombre, valor) VALUES (%s, %s)", ('green', green))
    cursor.execute("INSERT INTO sensors (nombre, valor) VALUES (%s, %s)", ('blue', blue))
    conn.commit()
    cursor.close()
    conn.close()

    return Response(
        json.dumps({'color': color, 'red': red, 'green': green, 'blue': blue}),
        mimetype='application/json'
    )


# --- PARTE 2B: RECORTADOR DE URLs ---
@app.route('/URL/<codigo>')
def acortador_url(codigo):
    if not session.get('logged_in'):
        flash('Debes iniciar sesion para usar el recortador de URLs')
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT url FROM short_urls WHERE codigo=%s", (codigo,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()

    if row is not None:
        return redirect(row[0], code=302)
    else:
        flash(f'El codigo "{codigo}" no existe en la base de datos')
        return redirect(url_for('main'))


# --- MEJORA 1: GESTIÓN WEB DEL RECORTADOR DE URLs ---
@app.route('/urls', methods=['GET', 'POST'])
def gestionar_urls():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor()

    if request.method == 'POST':
        codigo = request.form.get('codigo', '').strip()
        url_destino = request.form.get('url', '').strip()
        if codigo and url_destino:
            try:
                cursor.execute("REPLACE INTO short_urls (codigo, url) VALUES (%s, %s)", (codigo, url_destino))
                conn.commit()
                flash(f'URL guardada con codigo: {codigo}')
            except Exception as e:
                flash(f'Error al guardar URL: {e}')

    cursor.execute("SELECT codigo, url FROM short_urls")
    lista_urls = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template('urls.html', urls=lista_urls)


# --- MEJORA 2: EVOLUCIÓN HISTÓRICA DE SENSORES ---
@app.route('/historico', methods=['GET'])
def historico():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    sensor_sel = request.args.get('sensor', 'temperature')
    sensores_validos = ['temperature', 'humidity', 'light', 'sound', 'motion']
    if sensor_sel not in sensores_validos:
        sensor_sel = 'temperature'

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT time, valor FROM sensors WHERE nombre=%s ORDER BY time DESC LIMIT 20",
        (sensor_sel,)
    )
    registros = cursor.fetchall()

    cursor.execute(
        "SELECT MIN(valor), MAX(valor), ROUND(AVG(valor), 2) FROM sensors WHERE nombre=%s",
        (sensor_sel,)
    )
    stats = cursor.fetchone()
    cursor.close()
    conn.close()

    return render_template('historico.html', sensor_sel=sensor_sel, registros=registros, stats=stats)


if __name__ == '__main__':
    app.debug = True
    app.run(host='0.0.0.0', port=5000)	

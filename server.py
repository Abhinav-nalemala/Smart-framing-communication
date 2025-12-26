from flask import Flask, request, jsonify, render_template_string
import ssl
import sqlite3
import hashlib

app = Flask(__name__)

# Database
conn = sqlite3.connect("iot.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""CREATE TABLE IF NOT EXISTS data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    temperature REAL,
    humidity REAL,
    soil REAL,
    hash TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
)""")

def generate_hash(temp, hum, soil):
    text = f"{temp}{hum}{soil}"
    return hashlib.sha256(text.encode()).hexdigest()


@app.route("/data", methods=["POST"])
def receive_data():
    d = request.json
    temp = d["temperature"]
    hum = d["humidity"]
    soil = d["soil"]
    h = generate_hash(temp, hum, soil)   
    # update hashing
    print("INSERT HASH INPUT:", f"{temp}{hum}{soil}")
    print("INSERT HASH OUTPUT:", h)

    cursor.execute("INSERT INTO data (temperature, humidity, soil, hash) VALUES (?, ?, ?, ?)",
                   (temp, hum, soil, h))
    conn.commit()
    return {"status": "success", "hash": h}


# Dashboard API — returns latest 50 rows
@app.route("/api/latest")
def latest_data():
    cursor.execute("SELECT * FROM data ORDER BY id DESC LIMIT 50")
    rows = cursor.fetchall()
    return jsonify(rows)
@app.route("/api/check")
def check_integrity():
    cursor.execute("SELECT id, temperature, humidity, soil, hash FROM data")
    rows = cursor.fetchall()
    result = []

    for r in rows:
        temp = r[1]
        hum = r[2]
        soil = r[3]

        # Soil MUST match insert format → integer only (no .0)
        if isinstance(soil, float):
            soil_str = str(int(soil))
        else:
            soil_str = str(soil)

        text = f"{temp}{hum}{soil_str}"
        recomputed_hash = hashlib.sha256(text.encode()).hexdigest()

        status = "OK" if recomputed_hash == r[4] else "TAMPERED"
        result.append([r[0], status])

    return jsonify(result)
# Dashboard UI — dark theme, live updating
@app.route("/")
def dashboard():
    page = """
    <html>
    <head>
      <title>Secure IoT Dashboard</title>
      <style>
        body { background: #0d0d0d; color: white; font-family: Arial; text-align: center; }
        h1 { color: cyan; }
        table { width: 90%; margin: auto; border-collapse: collapse; }
        th, td { padding: 10px; border-bottom: 1px solid #333; }
        #chart { width: 90%; height: 350px; margin: auto; }
      </style>
      <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    </head>
    <body>
      <h1>Smart Farming – Secure IoT Dashboard</h1>
      <button onclick="verify()" style="padding:10px 20px;background:orange;color:black;border:none;font-size:18px;border-radius:8px;cursor:pointer;">Verify Blockchain Integrity</button>
<h2 id="status"></h2>
      <canvas id="chart"></canvas>
      <br>
      <table>
        <tr><th>ID</th><th>Temp</th><th>Humidity</th><th>Soil</th><th>Hash</th><th>Timestamp</th></tr>

        <tbody id="tbl"></tbody>
      </table>
    <script>
      async function verify() {
  let res = await fetch("/api/check?ts=" + Date.now());
  let data = await res.json();

  let tampered = data.some(r => r[1] === "TAMPERED");

  if (tampered) {
    document.getElementById("status").innerHTML = "⚠ ALERT: Data has been altered!";
    document.getElementById("status").style.color = "red";
  } else {
    document.getElementById("status").innerHTML = "✔ Blockchain verified — No tampering detected";
    document.getElementById("status").style.color = "lightgreen";
  }
}
      async function refresh() {
        let res = await fetch("/api/latest");
        let data = await res.json();

        // Fill Table
        let tab = "";
        data.forEach(r => {
          tab += `<tr><td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td><td>${r[3]}</td><td>${r[4]}</td><td>${r[5]}</td></tr>`;
        });
        document.getElementById("tbl").innerHTML = tab;

        // Graph data
        let labels = data.map(r => r[4]).reverse();
        let temps = data.map(r => r[1]).reverse();
        let hums = data.map(r => r[2]).reverse();
        let soil = data.map(r => r[3]).reverse();




        if (window.chartObj) window.chartObj.destroy();
        const ctx = document.getElementById('chart');
        window.chartObj = new Chart(ctx, {
          type: 'line',
          data: {
            labels: labels,
            datasets: [
              { label: "Temp", data: temps, borderColor: "cyan", tension: 0.3 },
              { label: "Humidity", data: hums, borderColor: "magenta", tension: 0.3 },
              { label: "Soil", data: soil, borderColor: "orange", tension: 0.3 }
            ]
          }
        });
      }
      setInterval(refresh, 3000);
      refresh();
    </script>
    </body></html>
    """
    return render_template_string(page)

if __name__ == "__main__":
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("server.crt", "server.key")
    app.run(host="0.0.0.0", port=5000, ssl_context=context)
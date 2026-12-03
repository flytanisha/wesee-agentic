// Minimal token server for the WESEE embedded chat.
// Serves index.html and signs a JWT at GET /createJWT using YOUR private key.
//
// Setup:
//   npm init -y && npm install express jsonwebtoken
//   openssl genrsa -out jwt.key 4096
//   openssl rsa -in jwt.key -pubout -out jwt.key.pub   # upload jwt.key.pub in Orchestrate embed security settings
//   node server.js
//   open http://localhost:5555

const fs = require("fs");
const path = require("path");
const express = require("express");
const jwt = require("jsonwebtoken");

const PRIVATE_KEY = fs.readFileSync(path.join(__dirname, "jwt.key"));
const app = express();

app.get("/createJWT", (req, res) => {
  const token = jwt.sign(
    { sub: "wesee-anonymous", context: { app: "WESEE" } },
    PRIVATE_KEY,
    { algorithm: "RS256", expiresIn: "1h" }
  );
  res.type("text/plain").send(token);
});

app.use(express.static(__dirname));
app.listen(5555, () => console.log("WESEE chat on http://localhost:5555"));

// Minimal token server for the WESEE embedded chat.
// - GET /createJWT         signs a JWT with YOUR private key (jwt.key)
// - GET /chat-embed.js     the chat script, shared by every page
// - GET /                  wesee-chat/index.html (standalone demo page)
// - GET /indiannavy.gov.in/index.html   the Indian Navy mirror (../indiannavy-mirror)
//
// Setup:
//   npm init -y && npm install express jsonwebtoken
//   openssl genrsa -out jwt.key 4096
//   openssl rsa -in jwt.key -pubout -out jwt.key.pub
//   ./enable-security.sh      # registers jwt.key.pub with Orchestrate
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

// Serve only the files that are meant to be public. Never serve __dirname as a whole:
// that would expose jwt.key.
app.get("/", (req, res) => res.sendFile(path.join(__dirname, "index.html")));
app.get("/chat-embed.js", (req, res) => res.sendFile(path.join(__dirname, "chat-embed.js")));
// Second Orchestrate instance (wesee3): same page, separate chat script.
app.get("/wesee3", (req, res) => res.sendFile(path.join(__dirname, "index.wesee3.html")));
app.get("/chat-embed.wesee3.js", (req, res) => res.sendFile(path.join(__dirname, "chat-embed.wesee3.js")));
app.use(express.static(path.join(__dirname, "..", "indiannavy-mirror")));

app.listen(5555, () => console.log("WESEE chat on http://localhost:5555"));

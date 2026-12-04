// ---- Settings you may need to change ----
// On-prem / air-gapped: set to your internal Orchestrate URL.
var HOST_URL = "https://ca-tor.watson-orchestrate.cloud.ibm.com";
// Required when embed security is on. "live" environment of fleet_supervisor_agent.
// (draft = 621905bc-702f-4087-89dc-cfec3282f932, but draft has no deployed version.)
var AGENT_ENVIRONMENT_ID = "28209f4c-20ad-4bab-a05a-f6a7fb0a6414";
// Endpoint of the token server (see server.js). Leave as is when using the bundled server.
var JWT_URL = "/createJWT";
// Seconds before the chat icon appears.
var LAUNCHER_DELAY_SEC = 3;
// Size of the chat window once the icon is clicked (capped to the browser window).
var CHAT_WIDTH_PX = 700;
var CHAT_HEIGHT_PX = 800;
// -----------------------------------------

async function getToken() {
  try {
    var res = await fetch(JWT_URL, { credentials: "include" });
    if (!res.ok) throw new Error(res.status + " " + res.statusText);
    return await res.text();
  } catch (e) {
    console.warn("[WESEE chat] No JWT token (security must be off in Orchestrate):", e);
    return null;
  }
}

function onChatLoad(instance) {
  window.wxoChatInstance = instance;
  // Fetch a fresh token when the current one expires.
  instance.on("authTokenNeeded", async function (event) {
    var t = await getToken();
    if (t) event.authToken = t;
  });
}

function loadChat() { getToken().then(function (token) {
  var chatOptions = {
    agentId: "77529e28-2c05-4d1c-8674-c285b24caa86",
    onLoad: onChatLoad
  };
  if (AGENT_ENVIRONMENT_ID) chatOptions.agentEnvironmentId = AGENT_ENVIRONMENT_ID;

  window.wxOConfiguration = {
    orchestrationID: "04aeef6b5b8f4be58028eaf2921f58d4_ad6ea57a-95e9-45e1-8364-33a1cc17d0f3",
    hostURL: HOST_URL,
    deploymentPlatform: "ibmcloud",   // IBM Cloud only; remove for on-prem
    crn: "crn:v1:bluemix:public:watsonx-orchestrate:ca-tor:a/04aeef6b5b8f4be58028eaf2921f58d4:ad6ea57a-95e9-45e1-8364-33a1cc17d0f3::",
    layout: {
      form: "float",
      width: Math.min(CHAT_WIDTH_PX, window.innerWidth - 40) + "px",
      height: Math.min(CHAT_HEIGHT_PX, window.innerHeight - 40) + "px"
    },
    chatOptions: chatOptions
  };
  if (token) window.wxOConfiguration.token = token;

  var script = document.createElement("script");
  script.src = HOST_URL + "/wxochat/wxoLoader.js?embed=true";
  script.addEventListener("load", function () { wxoLoader.init(); });
  document.head.appendChild(script);
}); }

// Chat icon (launcher) appears after the delay.
setTimeout(loadChat, LAUNCHER_DELAY_SEC * 1000);

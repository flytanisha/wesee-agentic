// Chat script for the NEW Orchestrate instance (wesee3, account e4ccf8d9...). The original chat-embed.js is unchanged.
// ---- Settings you may need to change ----
var HOST_URL = "https://ca-tor.watson-orchestrate.cloud.ibm.com";
// "live" environment of fleet_supervisor_agent on wesee3. Fill in after the agent is deployed to live:
//   orchestrate agents deploy -n fleet_supervisor_agent   (then read environments[] of the agent)
// (draft = 508eacaa-0337-4e11-9e50-846d21ab074a, but draft has no deployed version.)
var AGENT_ENVIRONMENT_ID = "ad7722e5-a8d8-4ed2-9e36-b2b0caf20239";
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
    agentId: "c5b2822b-65f7-4f17-8ace-eb4fb3fd63f3",
    onLoad: onChatLoad
  };
  if (AGENT_ENVIRONMENT_ID) chatOptions.agentEnvironmentId = AGENT_ENVIRONMENT_ID;

  window.wxOConfiguration = {
    orchestrationID: "e4ccf8d93dc44c42a55429a0ace7e87c_c23a4360-cf86-43d5-bd73-ed7640acb8c9",
    hostURL: HOST_URL,
    deploymentPlatform: "ibmcloud",   // IBM Cloud only; remove for on-prem
    crn: "crn:v1:bluemix:public:watsonx-orchestrate:ca-tor:a/e4ccf8d93dc44c42a55429a0ace7e87c:c23a4360-cf86-43d5-bd73-ed7640acb8c9::",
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

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TOPICS = new Set(["commercial-license", "partnership", "other"]);

function jsonResponse(body, status) {
  return new Response(JSON.stringify(body), {
    status: status || 200,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
    },
  });
}

function trimField(value) {
  if (value === undefined || value === null) {
    return "";
  }
  return String(value).trim();
}

export async function onRequest(context) {
  if (context.request.method !== "POST") {
    return jsonResponse({ ok: false, error: "Method not allowed." }, 405);
  }

  if (!context.env.CONTACT_INQUIRIES) {
    return jsonResponse(
      { ok: false, error: "Contact form is temporarily unavailable." },
      503
    );
  }

  var contentType = context.request.headers.get("content-type") || "";
  var payload;

  try {
    if (contentType.indexOf("application/json") !== -1) {
      payload = await context.request.json();
      if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
        return jsonResponse({ ok: false, error: "Invalid request body." }, 400);
      }
    } else {
      var form = await context.request.formData();
      payload = {};
      form.forEach(function (value, key) {
        if (typeof value === "string") {
          payload[key] = value;
        }
      });
    }
  } catch (err) {
    return jsonResponse({ ok: false, error: "Invalid request body." }, 400);
  }

  if (trimField(payload.website)) {
    return jsonResponse({ ok: false, error: "Unable to send your message." }, 400);
  }

  var name = trimField(payload.name);
  var company = trimField(payload.company);
  var email = trimField(payload.email);
  var topic = trimField(payload.topic);
  var message = trimField(payload.message);

  if (!name || name.length > 200) {
    return jsonResponse({ ok: false, error: "Enter your name (200 characters max)." }, 400);
  }
  if (company.length > 200) {
    return jsonResponse({ ok: false, error: "Company name is too long (200 characters max)." }, 400);
  }
  if (!EMAIL_RE.test(email)) {
    return jsonResponse({ ok: false, error: "Enter a valid email address." }, 400);
  }
  if (!TOPICS.has(topic)) {
    return jsonResponse({ ok: false, error: "Choose a topic." }, 400);
  }
  if (message.length < 10 || message.length > 5000) {
    return jsonResponse(
      { ok: false, error: "Message must be between 10 and 5000 characters." },
      400
    );
  }

  var stamp = new Date().toISOString();
  var id = crypto.randomUUID();
  var key = stamp.replace(/[:.]/g, "-") + "-" + id;
  var record = {
    timestamp: stamp,
    name: name,
    company: company || null,
    email: email,
    topic: topic,
    message: message,
  };

  try {
    await context.env.CONTACT_INQUIRIES.put(key, JSON.stringify(record));
  } catch (err) {
    return jsonResponse({ ok: false, error: "Unable to save your message. Try again later." }, 500);
  }

  return jsonResponse({ ok: true });
}
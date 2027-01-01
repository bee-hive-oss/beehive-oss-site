// Send visitors on the old pages.dev hostname to the new domain.
// Only the exact production hostname is redirected, so preview and branch
// hosts such as <hash>.beehive-oss.pages.dev keep working.
export async function onRequest(context) {
  var url = new URL(context.request.url);
  if (url.hostname.toLowerCase() === "beehive-oss.pages.dev") {
    return new Response(null, {
      status: 301,
      headers: { Location: "https://beehiveoss.org" + url.pathname + url.search },
    });
  }
  return context.next();
}

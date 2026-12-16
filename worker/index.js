// Serves the generated site in public/. The projects hub (projects.alexleloup.com)
// forwards /college-data-feeds/* here through a service binding.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/" || url.pathname === "") {
      return Response.redirect(new URL("/college-data-feeds/", url), 302);
    }
    return env.ASSETS.fetch(request);
  },
};

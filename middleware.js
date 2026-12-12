// Password protection for the whole site (Vercel Edge Middleware).
//
// How it works:
// - The password comes from the SITE_PASSWORD environment variable,
//   which Hasan sets himself in Vercel:
//     Project -> Settings -> Environment Variables -> SITE_PASSWORD
//   then redeploy. The password value is NEVER stored in this repo.
// - If SITE_PASSWORD is not set, every request passes through
//   (site stays open until the variable is set + redeployed).
// - If it is set, visitors must log in with HTTP Basic Auth:
//   any username works (e.g. "admin"), password must match exactly.
//   Wrong/missing password -> 401 and the browser shows a login box.

export const config = {
  // Protect everything: pages, queue-data.csv, queue-stats.json, all.
  matcher: "/:path*",
};

export default function middleware(request) {
  const password = process.env.SITE_PASSWORD;

  // Not configured yet -> site open (set SITE_PASSWORD + redeploy to lock).
  if (!password) {
    return; // continue to the requested page/file
  }

  const auth = request.headers.get("authorization") || "";
  if (auth.startsWith("Basic ")) {
    let decoded = "";
    try {
      decoded = atob(auth.slice(6));
    } catch (e) {
      decoded = "";
    }
    const sep = decoded.indexOf(":");
    const given = sep >= 0 ? decoded.slice(sep + 1) : "";
    if (given === password) {
      return; // correct password -> continue
    }
  }

  return new Response("Password required / পাসওয়ার্ড প্রয়োজন", {
    status: 401,
    headers: {
      "WWW-Authenticate": 'Basic realm="Protected"',
      "Content-Type": "text/plain; charset=utf-8",
    },
  });
}

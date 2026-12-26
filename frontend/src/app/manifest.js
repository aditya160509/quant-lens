/** Lets a browser install ATLAS as an app with a window of its own. */
export default function manifest() {
  return { name: "ATLAS", short_name: "ATLAS", start_url: "/studio", display: "standalone", background_color: "#000000", theme_color: "#000000", icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }] };
}

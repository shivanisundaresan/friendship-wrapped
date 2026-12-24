import "./globals.css";
import config from "../config.json" with { type: "json" };

export const metadata = { title: `${config.year} friendship wrapped`, robots: { index: false, follow: false } };
export const viewport = { width: "device-width", initialScale: 1, viewportFit: "cover", themeColor: "#B9B7B4" };

/* the same white flecks as the album page, in the same places every time */
let seed = 7;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const FLECKS = Array.from({ length: 40 }, () => {
  const s = 3 + rnd() * 7;
  return { left: `${(rnd() * 100).toFixed(1)}%`, top: `${(rnd() * 100).toFixed(1)}%`, width: `${s.toFixed(1)}px`,
    height: `${(s * (0.6 + rnd() * 0.6)).toFixed(1)}px`, transform: `rotate(${Math.round(rnd() * 90)}deg)` };
});

export default function Layout({ children }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link href="https://fonts.googleapis.com/css2?family=Courier+Prime:wght@400;700&display=swap" rel="stylesheet" />
      </head>
      <body>
        <main className="page">
          {FLECKS.map((style, i) => <i className="fleck" style={style} key={i} />)}
          <h1 className="wrapped"><b>{config.year}</b> friendship wrapped</h1>
          {children}
        </main>
      </body>
    </html>
  );
}

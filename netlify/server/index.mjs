// Netlify Server entry for Dua Wall. It starts the existing server.js
// unchanged. Netlify supplies PORT, and the server must listen on it.
//
// server.js is loaded with require() rather than import, so the build packages
// it as its own file instead of bundling it into this one. That keeps its
// __dirname at the project root, where it finds seed-duas.json and public/.
import { createRequire } from 'node:module';

// Sign-in links and passkeys use PUBLIC_URL. If it isn't set, use the
// site's main address, which Netlify provides as URL. This must happen
// before server.js loads, because it reads PUBLIC_URL at load time.
process.env.PUBLIC_URL ||= process.env.URL;

const require = createRequire(import.meta.url);
const { start } = require('../../server.js');

// The filesystem is read-only except /tmp, so the SQLite database lives there.
// /tmp is cleared whenever the server instance stops (after about 5 minutes
// idle, and on every deploy), so data does not persist.
const dataFile = process.env.DATA_FILE || '/tmp/data.db';

await start({ port: Number(process.env.PORT), file: dataFile });

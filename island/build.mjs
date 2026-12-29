import {readFileSync} from 'node:fs';
import {build} from 'esbuild';

const options = {
  bundle:true, minify:true, format:'esm', target:'es2022', logLevel:'info',
};
await build({...options, entryPoints:['activity.js'], outfile:'static/discord-activity.js'});
// Deliver a single same-origin, versioned module through Discord's proxy.
const license = readFileSync('node_modules/three/LICENSE', 'utf8');
await build({
  ...options, entryPoints:['harbor/index.js'], outfile:'static/harbor.js',
  loader:{'.gz':'binary'}, banner:{js:'/*! Three.js\n' + license + '*/'},
});

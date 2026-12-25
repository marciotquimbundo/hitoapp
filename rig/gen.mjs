// Synthetic library: ALBUMS albums x 10 tracks, tiny tagged MP3s built from one real 1s MP3.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
const [, , out, seedFile, albumsArg] = process.argv;
const ALBUMS = Number(albumsArg);
const all = readFileSync(seedFile);
const starts = []; for (let o = 0; o + 4 <= all.length;) { if (all[o] !== 0xff) throw new Error('lost sync ' + o); starts.push(o); o += Math.floor(72 * 8000 / 22050) + ((all[o + 2] >> 1) & 1); }
const slice = (i) => all.subarray(starts[i * 38], starts[(i + 1) * 38]);
const words = 'amber river stone hollow echo velvet north signal garden silver paper lantern orbit winter copper meadow static harbor violet thunder quiet marble canyon ember tidal mirror saffron cobalt drift willow neon atlas'.split(' ');
const genres = ['Rock', 'Jazz', 'Electronic', 'Folk', 'Soul', 'Classical', 'Hip-Hop', 'Semba', 'Kizomba', 'Ambient', 'Metal', 'Pop'];
const w = (n) => words[n % words.length];
const cap = (s) => s[0].toUpperCase() + s.slice(1);
const sync = (v) => Buffer.from([(v >> 21) & 127, (v >> 14) & 127, (v >> 7) & 127, v & 127]);
const frame = (id, text) => { const p = Buffer.concat([Buffer.from([3]), Buffer.from(text)]); return Buffer.concat([Buffer.from(id), sync(p.length), Buffer.from([0, 0]), p]); };
let n = 0;
for (let a = 0; a < ALBUMS; a++) {
  const artistNo = Math.floor(a / 2);
  const artist = a < 100 ? 'Prolific 1000' : a < 130 ? 'Prolific 300' : a < 140 ? 'Prolific 100' : `${cap(w(artistNo))} ${cap(w(artistNo * 7 + 3))} ${artistNo}`;
  const album = `${cap(w(a * 5 + 1))} ${cap(w(a * 3 + 2))} ${a}`;
  const dir = `${out}/${String(a % 100).padStart(2, '0')}/${artist}/${album}`;
  mkdirSync(dir, { recursive: true });
  for (let t = 1; t <= 10; t++) {
    const title = `${cap(w(n * 11 + 5))} ${w(n * 13 + 7)} ${w(n + 1)} ${n}`;
    const performer = n % 9 === 0 ? `${artist} feat. ${cap(w(artistNo + 9))} ${cap(w((artistNo + 1) * 7 + 3))} ${artistNo + 1}` : artist;
    const frames = Buffer.concat([frame('TIT2', title), frame('TPE1', performer), frame('TPE2', artist), frame('TALB', album), frame('TRCK', `${t}/10`), frame('TDRC', String(1960 + (a % 65))), frame('TCON', genres[a % genres.length])]);
    writeFileSync(`${dir}/${String(t).padStart(2, '0')} ${title}.mp3`, Buffer.concat([Buffer.from('ID3'), Buffer.from([4, 0, 0]), sync(frames.length), frames, slice(n)]));
    n++;
  }
}
console.log(`${n} files`);

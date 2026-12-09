// Pinned native-owner repair for Baileys#1910. Remove only after replacement passes native ACK gates.
import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
const base = new URL('../node_modules/@whiskeysockets/baileys/', import.meta.url);
const path = new URL('lib/Socket/messages-recv.js', base);
const version = JSON.parse(await readFile(new URL('package.json', base), 'utf8')).version;
const source = await readFile(path, 'utf8');
const before = 'f949a18ee1dfef50a00a767bc2fd5e696dc7b2c1af386a31b4ac7fbb167b6519';
const original = "                    cleanMessage(msg, authState.creds.me.id);\n                    await upsertMessage(msg, node.attrs.offline ? 'append' : 'notify');";
const repaired = "                    cleanMessage(msg, authState.creds.me.id);\n" +
"                    // Fyralis: restore clean-decrypt transport ACK (Baileys#1910).\n" +
"                    if (msg.messageStubType !== proto.WebMessageInfo.StubType.CIPHERTEXT\n" +
"                        && !(getBinaryNodeChild(node, 'unavailable') && !encNode)) {\n" +
"                        await sendMessageAck(node);\n" +
"                    }\n" +
"                    await upsertMessage(msg, node.attrs.offline ? 'append' : 'notify');";
const digest = value => createHash('sha256').update(value).digest('hex');
if (version !== '6.7.24') throw new Error('Review native receive ACK repair for changed Baileys version');
const unpatched = source.replace(repaired, original);
if (digest(unpatched) !== before || unpatched.split(original).length !== 2) {
  throw new Error('Baileys receive source differs from reviewed native ACK boundary');
}
if (source === unpatched) await writeFile(fileURLToPath(path), source.replace(original, repaired));
process.stdout.write('Verified pinned Baileys clean-decrypt ACK repair\n');

// Preserve berths when Discord changes channel order or reorders a voice roster.
// Site 0 is the server island. A member in room -1 has no visible voice channel.
function islandWorld(world, previous) {
  const channels = new Map(world.channels.map(channel => [channel.id, channel]));
  const rooms = Array(channels.size + 1).fill(null);
  const indices = new Map();
  function place(channel, index) {
    indices.set(channel.id, index);
    const last = previous?.rooms[previous.indices.get(channel.id)];
    rooms[index] = {id:channel.id, name:channel.name, theme:last?.theme, members:[]};
    channels.delete(channel.id);
  }
  for (let i = 1; i < rooms.length; i++) {
    const channel = channels.get(previous?.rooms[i]?.id);
    if (channel) place(channel, i);
  }
  let empty = 1;
  for (const channel of channels.values()) {
    while (rooms[empty]) empty++;
    place(channel, empty);
  }
  // Deleting an early channel may compact the map, but a surviving village
  // keeps its architecture. Give new channels the least used theme.
  const usage = [0,0,0,0];
  for (const room of rooms.slice(1)) if (room.theme !== undefined) usage[room.theme]++;
  for (const room of rooms.slice(1)) {
    if (room.theme !== undefined) continue;
    room.theme = usage.indexOf(Math.min(...usage));
    usage[room.theme]++;
  }
  const byId = new Map();
  for (const user of world.members) {
    const room = indices.get(user.channel_id) ?? -1;
    if (room === -1 && user.id !== world.self_id) continue;
    const hours = Math.max(0, user.seconds) / 3600;
    const member = {...user, hours, level:IslandModels.tier(hours) + 1, room, slot:-1};
    byId.set(user.id, member);
    if (room > 0) rooms[room].members.push(member);
  }
  const me = byId.get(world.self_id);
  if (!me) throw new Error('Missing viewer');
  for (const room of rooms.slice(1)) {
    // Keep each ship in place and leave departing berths clear for this poll.
    // Only current residents carry their slot forward into the next snapshot.
    const last = previous?.rooms[previous.indices.get(room.id)];
    const reserved = new Set();
    for (const old of last?.members ?? []) {
      reserved.add(old.slot);
      const member = byId.get(old.id);
      if (member?.channel_id === room.id) member.slot = old.slot;
    }
    let next = 0;
    for (const member of room.members) {
      if (member.slot >= 0) continue;
      while (reserved.has(next)) next++;
      member.slot = next++;
    }
  }
  return {rooms, indices, me, byId, guild:world.guild, serverHours:world.seconds / 3600};
}

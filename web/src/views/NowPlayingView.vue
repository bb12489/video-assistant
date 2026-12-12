<script setup>
// «Reproductores»: lo que suena en cada reproductor ahora mismo, como la
// pantalla de reproductores de Music Assistant. Solo lee `players` y
// `nowPlaying` (los alimenta el sondeo de ShellView) y manda pausa/play/stop.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { players, nowPlaying, pauseOn, resumeOn, stopOn, playerIcon } from '../lib/players'

const { t } = useI18n()

const cards = computed(() => players.value.map((p) => ({
  p,
  n: nowPlaying.value.find((x) => x.id === p.id) || null,
})))

const stateOf = (n) => (n?.playing && !n.paused ? 'playing' : n?.paused ? 'paused' : 'idle')
const hasMedia = (n) => !!n && (n.playing || n.paused)
const pct = (n) => (n?.position != null && n?.duration
  ? Math.min(100, Math.max(0, (n.position / n.duration) * 100)) : null)
const clock = (s) => {
  s = Math.max(0, Math.round(s || 0))
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60
  return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(x).padStart(2, '0')
}
const art = (n) => (n?.thumb && (n.thumb.startsWith('http') || n.thumb.startsWith('/')) ? n.thumb : '')
const sub = (n) => {
  if (!n) return ''
  if (n.show) return n.season != null && n.ep != null ? `${n.show} · S${n.season}E${n.ep}` : n.show
  return ''
}

async function toggle(c) {
  try {
    if (c.n?.paused) await resumeOn(c.p.id)
    else await pauseOn(c.p.id)
  } catch (e) {
    window.dispatchEvent(new CustomEvent('va:toast', { detail: String(e.message || e) }))
  }
}
async function stop(c) {
  try { await stopOn(c.p.id) } catch (e) {
    window.dispatchEvent(new CustomEvent('va:toast', { detail: String(e.message || e) }))
  }
}
</script>

<template>
  <div class="np-wrap">
    <div v-if="!cards.length" class="text-body-2 pa-4">{{ t('play.noPlayers') }}</div>
    <div class="np-grid">
      <div v-for="c in cards" :key="c.p.id" class="np-card" :class="'np-' + stateOf(c.n)">
        <div class="np-art">
          <img v-if="art(c.n)" :src="art(c.n)" alt="">
          <v-icon v-else size="34">{{ playerIcon(c.p) }}</v-icon>
        </div>
        <div class="np-body">
          <div class="np-head">
            <span class="np-name text-truncate">{{ c.p.name }}</span>
            <span class="np-state">{{ t('nowPlaying.' + stateOf(c.n)) }}</span>
          </div>
          <template v-if="hasMedia(c.n)">
            <div class="np-title text-truncate">{{ c.n.title }}</div>
            <div v-if="sub(c.n)" class="np-sub text-truncate">{{ sub(c.n) }}</div>
            <div v-if="pct(c.n) !== null" class="np-prog">
              <div class="np-bar"><div class="np-fill" :style="{ width: pct(c.n) + '%' }" /></div>
              <span>{{ clock(c.n.position) }} / {{ clock(c.n.duration) }}</span>
            </div>
          </template>
          <div v-else class="np-sub">{{ c.n?.error || t('nowPlaying.nothing') }}</div>
        </div>
        <div v-if="hasMedia(c.n)" class="np-ctl">
          <v-btn icon variant="text" size="small" @click="toggle(c)">
            <v-icon size="22">{{ c.n.paused ? 'mdi-play' : 'mdi-pause' }}</v-icon>
          </v-btn>
          <v-btn icon variant="text" size="small" @click="stop(c)">
            <v-icon size="20">mdi-stop</v-icon>
          </v-btn>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.np-wrap { padding: 16px; }
.np-grid { display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); }
.np-card {
  display: flex; align-items: center; gap: 14px; padding: 14px;
  border-radius: 12px; border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.03);
}
.np-playing { border-color: rgba(3, 169, 244, 0.7); background: rgba(3, 169, 244, 0.07); }
.np-art {
  width: 72px; height: 72px; flex: none; border-radius: 8px; overflow: hidden;
  background: rgba(255, 255, 255, 0.08); display: flex; align-items: center; justify-content: center;
}
.np-art img { width: 100%; height: 100%; object-fit: cover; }
.np-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.np-head { display: flex; align-items: center; gap: 8px; min-width: 0; }
.np-name { font-size: 14.5px; font-weight: 600; }
.np-state {
  font-size: 10.5px; color: #cfcfcf; background: rgba(255, 255, 255, 0.12);
  border-radius: 6px; padding: 2px 8px; flex: none;
}
.np-title { font-size: 13.5px; }
.np-sub { font-size: 12px; color: #9a9a9a; }
.np-prog { display: flex; align-items: center; gap: 8px; font-size: 11px; color: #9a9a9a; }
.np-bar { flex: 1; height: 4px; border-radius: 2px; background: rgba(255, 255, 255, 0.15); }
.np-fill { height: 100%; border-radius: 2px; background: #03a9f4; }
.np-ctl { display: flex; flex: none; }
</style>

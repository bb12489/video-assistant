<script setup>
// «Cámaras»: las cámaras de los servidores go2rtc con una captura que se
// refresca, y un botón para verlas en el reproductor que elijas. Alta y baja
// de servidores go2rtc desde aquí (la API es /api/cameras y /api/sources/go2rtc).
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../lib/api'
import { players, playCtx, defaultPlayer, playOn, playerIcon } from '../lib/players'

const { t } = useI18n()
const servers = ref([])
const loading = ref(true)
const tick = ref(Date.now())
const bad = ref({})            // capturas que fallaron: "srcId/name" -> true
let timer = null

const toast = (m) => window.dispatchEvent(new CustomEvent('va:toast', { detail: m }))

async function load() {
  try { servers.value = (await api.get('/api/cameras')).sources } catch (e) {
    servers.value = []
    toast(String(e.message || e))
  } finally { loading.value = false }
}
const cams = computed(() => servers.value.flatMap((s) =>
  s.cameras.map((c) => ({ ...c, srcId: s.id, server: s.name }))))

const snap = (c) => `/api/cameras/${c.srcId}/snapshot?name=${encodeURIComponent(c.name)}&t=${tick.value}`
const key = (c) => `${c.srcId}/${c.name}`

// reproductor destino: el que controla la barra, si no el de esta pestaña
const target = computed(() => players.value.find((p) => p.id === playCtx.playerId)
  || defaultPlayer())
const others = computed(() => players.value)

async function play(c, p) {
  const dest = p || target.value
  if (!dest) return toast(t('play.noPlayers'))
  try {
    await playOn(dest.id, c.target, '', '', { title: c.name, subtitle: c.server })
  } catch (e) { toast(String(e.message || e)) }
}

// --- alta / baja de servidores ---
const dlg = ref(false)
const form = ref({ name: '', url: 'http://', username: '', password: '' })
const saving = ref(false)
const err = ref('')
function openAdd() {
  form.value = { name: '', url: 'http://', username: '', password: '' }
  err.value = ''
  dlg.value = true
}
async function save() {
  saving.value = true; err.value = ''
  try {
    await api.post('/api/sources/go2rtc', { ...form.value, name: form.value.name.trim() })
    dlg.value = false
    await load()
  } catch (e) { err.value = String(e.message || e) } finally { saving.value = false }
}
async function removeServer(s) {
  if (!window.confirm(t('cameras.confirmRemove', { name: s.name }))) return
  try { await api.delete(`/api/sources/${s.id}`); await load() } catch (e) {
    toast(String(e.message || e))
  }
}

onMounted(() => {
  load()
  // refresco de capturas cada 10 s, solo con la pestaña a la vista
  timer = setInterval(() => { if (!document.hidden) { tick.value = Date.now(); bad.value = {} } }, 10000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <div class="cm-wrap">
    <div class="cm-top">
      <span class="text-body-2 cm-hint">{{ t('cameras.hint') }}</span>
      <v-btn variant="tonal" size="small" prepend-icon="mdi-plus" @click="openAdd">
        {{ t('cameras.addServer') }}
      </v-btn>
    </div>

    <div v-for="s in servers.filter((x) => !x.ok)" :key="'e' + s.id" class="cm-err">
      <v-icon size="18">mdi-alert-circle-outline</v-icon>
      <span><b>{{ s.name }}</b>: {{ s.error }}</span>
      <v-btn variant="text" size="x-small" @click="removeServer(s)">{{ t('cameras.remove') }}</v-btn>
    </div>

    <div v-if="!loading && !servers.length" class="cm-empty">
      <v-icon size="40">mdi-cctv</v-icon>
      <div>{{ t('cameras.empty') }}</div>
      <v-btn color="primary" variant="flat" @click="openAdd">{{ t('cameras.addServer') }}</v-btn>
    </div>
    <div v-else-if="!loading && !cams.length && servers.some((s) => s.ok)" class="cm-empty">
      {{ t('cameras.noStreams') }}
    </div>

    <div class="cm-grid">
      <div v-for="c in cams" :key="key(c)" class="cm-card">
        <div class="cm-shot" @click="play(c)">
          <img v-if="!bad[key(c)]" :src="snap(c)" :alt="c.name" loading="lazy"
               @error="bad[key(c)] = true">
          <v-icon v-else size="34">mdi-video-off-outline</v-icon>
          <div class="cm-play"><v-icon size="30">mdi-play-circle-outline</v-icon></div>
        </div>
        <div class="cm-foot">
          <div class="cm-meta">
            <span class="cm-name text-truncate">{{ c.name }}</span>
            <span class="cm-sub text-truncate">{{ c.server }}</span>
          </div>
          <v-menu location="top end" :offset="6">
            <template #activator="{ props }">
              <v-btn v-bind="props" icon variant="text" size="small" :title="t('play.playOn')">
                <v-icon size="20">mdi-television-play</v-icon>
              </v-btn>
            </template>
            <v-list density="compact" min-width="200" class="py-1">
              <v-list-subheader>{{ t('play.playOn') }}</v-list-subheader>
              <v-list-item v-for="p in others" :key="p.id" :title="p.name" @click="play(c, p)">
                <template #prepend><v-icon size="18">{{ playerIcon(p) }}</v-icon></template>
              </v-list-item>
              <v-list-item v-if="!others.length" :title="t('play.noPlayers')" disabled />
            </v-list>
          </v-menu>
        </div>
      </div>
    </div>

    <div v-if="servers.some((s) => s.ok)" class="cm-servers">
      <span v-for="s in servers.filter((x) => x.ok)" :key="'s' + s.id" class="cm-chip">
        {{ s.name }}
        <v-btn icon variant="text" size="x-small" :title="t('cameras.remove')"
               @click="removeServer(s)"><v-icon size="14">mdi-close</v-icon></v-btn>
      </span>
    </div>

    <v-dialog v-model="dlg" max-width="440">
      <v-card class="pa-4">
        <div class="text-h6 pb-3">{{ t('cameras.addServer') }}</div>
        <v-text-field v-model="form.name" :label="t('cameras.name')" density="compact"
                      variant="outlined" autofocus />
        <v-text-field v-model="form.url" :label="t('cameras.url')" density="compact"
                      variant="outlined" :hint="t('cameras.urlHint')" persistent-hint />
        <v-text-field v-model="form.username" :label="t('cameras.username')" density="compact"
                      variant="outlined" class="mt-3" />
        <v-text-field v-model="form.password" :label="t('cameras.password')" type="password"
                      density="compact" variant="outlined" />
        <div v-if="err" class="cm-formerr">{{ err }}</div>
        <div class="d-flex justify-end pt-2" style="gap: 8px">
          <v-btn variant="text" @click="dlg = false">{{ t('cameras.cancel') }}</v-btn>
          <v-btn color="primary" variant="flat" :loading="saving"
                 :disabled="!form.name.trim() || !form.url.trim()" @click="save">
            {{ t('cameras.add') }}
          </v-btn>
        </div>
      </v-card>
    </v-dialog>
  </div>
</template>

<style scoped>
.cm-wrap { padding: 16px; }
.cm-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
.cm-hint { color: #9a9a9a; }
.cm-grid { display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); }
.cm-card {
  border-radius: 12px; overflow: hidden; border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.03);
}
.cm-shot {
  position: relative; aspect-ratio: 16 / 9; background: #0c0c0c; cursor: pointer;
  display: flex; align-items: center; justify-content: center; color: #777;
}
.cm-shot img { width: 100%; height: 100%; object-fit: cover; display: block; }
.cm-play {
  position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
  opacity: 0; transition: opacity 0.15s; background: rgba(0, 0, 0, 0.35); color: #fff;
}
.cm-shot:hover .cm-play { opacity: 1; }
.cm-foot { display: flex; align-items: center; gap: 8px; padding: 8px 8px 8px 12px; }
.cm-meta { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.cm-name { font-size: 14px; font-weight: 600; }
.cm-sub { font-size: 11.5px; color: #8a8a8a; }
.cm-empty {
  display: flex; flex-direction: column; align-items: center; gap: 12px;
  padding: 56px 16px; color: #aaa; text-align: center;
}
.cm-err {
  display: flex; align-items: center; gap: 8px; font-size: 13px; padding: 8px 12px;
  margin-bottom: 10px; border-radius: 8px; background: rgba(244, 67, 54, 0.12); color: #ffb4ab;
}
.cm-servers { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 18px; }
.cm-chip {
  display: inline-flex; align-items: center; gap: 2px; font-size: 12px; color: #cfcfcf;
  background: rgba(255, 255, 255, 0.1); border-radius: 8px; padding: 2px 4px 2px 10px;
}
.cm-formerr { color: #ffb4ab; font-size: 13px; padding: 4px 2px; }
</style>

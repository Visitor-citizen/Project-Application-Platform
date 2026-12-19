<script setup>
import { ref } from 'vue';
const p = defineProps({
  title: String,
  fields: Array,
  values: Object,
  save: Function,
});
const emit = defineEmits(['close', 'saved']);
const values = ref(
  Object.fromEntries(
    p.fields.map((f) => [
      f.key,
      p.values?.[f.key] ??
        f.default ??
        (f.type === 'select' ? (f.options[0]?.value ?? f.options[0]) : ''),
    ]),
  ),
);
const busy = ref(false),
  error = ref('');
async function submit() {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  try {
    await p.save({ ...values.value });
    emit('saved');
    emit('close');
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <Teleport to="body">
    <div
      class="modal-overlay"
      @click.self="!busy && emit('close')"
      @keydown.esc="!busy && emit('close')"
    >
      <form class="dialog" role="dialog" aria-modal="true" :aria-label="title" @submit.prevent="submit">
        <h2>{{ title }}</h2>
        <label v-for="f in fields" :key="f.key" class="field">
          {{ f.label }}
          <select v-if="f.type === 'select'" v-model="values[f.key]" :required="f.required !== false">
            <option v-for="o in f.options" :key="o.value ?? o" :value="o.value ?? o">
              {{ o.label ?? o }}
            </option>
          </select>
          <textarea
            v-else-if="f.type === 'textarea'"
            v-model="values[f.key]"
            :required="f.required !== false"
            :minlength="f.min"
            :maxlength="f.max"
          ></textarea>
          <input
            v-else-if="f.type === 'number'"
            type="number"
            v-model.number="values[f.key]"
            :min="f.min ?? 0"
            :max="f.max"
            :required="f.required !== false"
          />
          <input
            v-else
            v-model="values[f.key]"
            :type="f.type || 'text'"
            :required="f.required !== false"
            :minlength="f.min"
            :maxlength="f.max"
          />
        </label>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <div class="actions">
          <button type="button" class="btn" @click="emit('close')">取消</button>
          <button class="primary" :disabled="busy">
            {{ busy ? '正在保存…' : '确认' }}
          </button>
        </div>
      </form>
    </div>
  </Teleport>
</template>

<script setup>
import {ref} from 'vue'
const props = defineProps(['host', 'request', 'onChanged'])
const dialog = ref(null)
const form = ref(null)
const busy = ref(false)
const message = ref('')

function open() {
  form.value.reset()
  message.value = ''
  dialog.value.showModal()
  form.value.elements.oldPassword.focus()
}
async function save() {
  if (busy.value) return
  const values = Object.fromEntries(new FormData(form.value))
  if (values.newPassword !== values.confirmPassword) {
    message.value = '两次输入的新密码不一致'
    return
  }
  busy.value = true
  message.value = ''
  try {
    await props.request('/api/me/password', {method:'POST', body:JSON.stringify(values)})
    window.PlatformLogin?.passwordChanged(values.newPassword)
    form.value.reset()
    dialog.value.close()
    props.onChanged()
  } catch (error) {
    message.value = error.message || '修改失败，请重试'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <Teleport :to="host"><button type="button" class="account-password-button" @click="open">修改密码</button></Teleport>
  <Teleport to="body">
    <dialog ref="dialog" class="account-password-dialog" @cancel="busy && $event.preventDefault()">
      <form ref="form" @submit.prevent="save">
        <h2>修改密码</h2>
        <label>原密码<input type="password" name="oldPassword" autocomplete="current-password" required></label>
        <label>新密码<input type="password" name="newPassword" autocomplete="new-password" minlength="6" maxlength="128" placeholder="6至128位" required></label>
        <label>确认新密码<input type="password" name="confirmPassword" autocomplete="new-password" minlength="6" maxlength="128" required></label>
        <p role="status">{{message}}</p>
        <div class="password-actions">
          <button type="button" data-cancel :disabled="busy" @click="dialog.close()">取消</button>
          <button type="submit" :disabled="busy">保存并重新登录</button>
        </div>
      </form>
    </dialog>
  </Teleport>
</template>

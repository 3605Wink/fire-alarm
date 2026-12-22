<script setup lang="ts">
import { RouterView } from 'vue-router';

</script>

<template>
  <div class="min-h-[calc(100vh-2rem)] max-h-screen grid grid-rows-1 grid-cols-1 p-6 bg-base-200">
    <router-view />
  </div>
</template>

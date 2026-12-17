<script setup lang="ts">
import { date, translatedLabel } from '../utils/catalogFormat'

import type { components } from '../composables/useApi/generated'

withDefaults(defineProps<{
  operations: components['schemas']['OperationRecord'][]
  showProject?: boolean
}>(), { showProject: true })

</script>

<template>
  <p v-if="!operations.length">{{ $t('ui.noOperations') }}</p>
  <div v-else class="table-scroll">
    <table>
      <thead>
        <tr>
          <th scope="col">{{ $t('ui.finishedAt') }}</th>
          <th scope="col">{{ $t('ui.operation') }}</th>
          <th v-if="showProject" scope="col">{{ $t('ui.project') }}</th>
          <th scope="col">{{ $t('ui.result') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="operation in operations" :key="operation.id">
          <td><time :datetime="operation.finished_at">{{ date(operation.finished_at) }}</time></td>
          <td>
            {{ translatedLabel('actions', operation.action) }}
            <details>
              <summary>{{ $t('ui.details') }}</summary>
              <small>{{ operation.action }} · #{{ operation.id }}</small>
              <small>{{ $t('operation.startedAt', { date: date(operation.started_at) }) }}</small>
              <pre v-if="Object.keys(operation.arguments).length">{{ JSON.stringify(operation.arguments, null, 2) }}</pre>
            </details>
          </td>
          <td v-if="showProject">{{ operation.project_path ?? '—' }}</td>
          <td>
            {{ translatedLabel('operation', operation.status) }}
            <small v-if="operation.error_code">{{ operation.error_code }}</small>
            <small v-if="operation.arguments.transition_changes?.length">{{ $t('operation.transitionCount', { count: operation.arguments.transition_changes.length }) }}</small>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.table-scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td {
  border-bottom: 1px solid #e1e5ea;
  padding: 0.65rem 0.75rem;
  text-align: left;
  vertical-align: top;
  overflow-wrap: anywhere;
}
time { white-space: nowrap; }
small { display: block; color: #586578; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>

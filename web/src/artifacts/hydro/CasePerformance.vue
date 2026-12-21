<script setup lang="ts">
import { b, evidenceText, metrics, number, partitionLabels, ratio, type Run } from './model'

defineProps<{ run: Run }>()
</script>
<template>
  <h4>{{ b('Evaluation split', 'Değerlendirme bölümleri') }}</h4>
  <p>{{ b('Samples were separated by group for evaluation.', 'Değerlendirmede örnekler gruplara göre ayrıldı.') }}</p>
  <details><summary>{{ b('Source split method', 'Kaynağın bölümleme yöntemi') }}</summary><p>{{ evidenceText(run.split.grouping) }}</p></details>
  <div class="table-wrap" tabindex="0" :aria-label="b('Data split', 'Veri bölümleri')">
    <table>
      <thead><tr>
        <th scope="col">{{ b('Partition', 'Bölüm') }}</th>
        <th scope="col">{{ b('Samples', 'Örnek') }}</th>
        <th scope="col">{{ b('Groups', 'Grup') }}</th>
        <th scope="col">{{ b('Positive samples', 'Pozitif örnek') }}</th>
      </tr></thead>
      <tbody>
        <tr v-for="[part, en, tr] in partitionLabels" :key="part">
          <th scope="row">{{ b(en, tr) }}</th>
          <td>{{ number(run.split[part], 0) }}</td>
          <td>{{ number(run.split.group_counts[part], 0) }}</td>
          <td>{{ number(run.split.positive_counts[part], 0) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
  <h4>{{ b('Held-out test metrics', 'Ayrılmış test ölçütleri') }}</h4>
  <dl class="hydro-meta">
    <div v-for="[label, value] in metrics(run)" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div>
  </dl>
  <h4>{{ b('Technical acceptance', 'Teknik kabul') }}</h4>
  <p>
    <strong>{{ run.eligible ? b('Passed the test threshold', 'Test eşiklerini karşıladı') : b('Below the test threshold', 'Test eşiklerinin altında') }}</strong>
    · {{ b('Minimum precision', 'Asgari kesinlik') }} {{ ratio(run.acceptance.minimum_precision) }}
    · {{ b('Minimum recall', 'Asgari duyarlılık') }} {{ ratio(run.acceptance.minimum_recall) }}
    · {{ b('Minimum samples per class', 'Sınıf başına asgari örnek') }} {{ number(run.acceptance.minimum_class_support, 0) }}
  </p>
  <p>{{ b('Field performance and subject-matter expert acceptance remain to be established.', 'Saha performansı ve alan uzmanı kabulü doğrulama bekliyor.') }}</p>
</template>

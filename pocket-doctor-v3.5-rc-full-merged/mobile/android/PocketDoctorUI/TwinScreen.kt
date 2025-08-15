
package com.pocketdoctor.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

@Composable
fun TwinScreen() {
    val scope = rememberCoroutineScope()
    var s by remember { mutableStateOf(TwinScenario()) }
    var res by remember { mutableStateOf<TwinResponse?>(null) }
    var error by remember { mutableStateOf<String?>(null) }

    Scaffold(topBar = { TopAppBar(title = { Text("Twin") }) }) { padding ->
        Column(Modifier.fillMaxSize().padding(padding).padding(16.dp)) {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp)) {
                    Text("Зміни звичок", fontWeight = FontWeight.Bold)
                    LabeledSlider("Тижнів: ${'$'}{s.weeks}", s.weeks.toFloat(), 4f, 12f) { s = s.copy(weeks = it.toInt()) }
                    LabeledSlider("+ Ходьба: ${'$'}{s.plus_walk_min_per_day} хв/день", s.plus_walk_min_per_day.toFloat(), 0f, 120f) { s = s.copy(plus_walk_min_per_day = it.toInt()) }
                    LabeledSlider("Δ Вага: ${'$'}{s.weight_change_percent.toInt()} %", s.weight_change_percent.toFloat(), -15f, 15f) { s = s.copy(weight_change_percent = it.toDouble()) }
                    LabeledSlider("Медитація: ${'$'}{s.meditation_days_per_week}x/тиж", s.meditation_days_per_week.toFloat(), 0f, 7f) { s = s.copy(meditation_days_per_week = it.toInt()) }
                    LabeledSlider("🛌 Раніше спати: ${'$'}{-kotlin.math.min(0f, s.sleep_schedule_shift_min.toFloat()).toInt()} хв", s.sleep_schedule_shift_min.toFloat(), -120f, 0f) { s = s.copy(sleep_schedule_shift_min = it.toInt()) }
                    Button(onClick = { scope.launch { try { res = twinSimulate(s); error = null } catch (e: Exception) { error = e.message } } }, enabled = TokenStore.isAuthenticated(), modifier = Modifier.padding(top=8.dp)) { Text("Симулювати") }
                }
            }
            Spacer(Modifier.height(12.dp))
            res?.let { r ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp)) {
                        Text("Прогноз (${ '$'}{r.weeks} тиж.)", fontWeight = FontWeight.Bold)
                        Metric("HRV", r.projections.point.hrv_ms, r.projections.ci50.hrv_ms, "мс")
                        Metric("VO₂max", r.projections.point.vo2max, r.projections.ci50.vo2max, "мл/кг/хв")
                        Metric("Сон", r.projections.point.sleep_hours, r.projections.ci50.sleep_hours, "год")
                        Metric("Пульс спокою", r.projections.point.resting_hr, r.projections.ci50.resting_hr, "уд/хв")
                        Text(r.disclaimer, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            error?.let { Text("Помилка: ${'$'}it", color = MaterialTheme.colorScheme.error) }
        }
    }
}

@Composable private fun LabeledSlider(label:String, value:Float, min:Float, max:Float, onChange:(Float)->Unit) { Text(label); Slider(value=value, onValueChange=onChange, valueRange = min..max) }
@Composable private fun Metric(name:String, value:Double, ci:List<Double>, unit:String) {
    Column {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) { Text(name, fontWeight = FontWeight.SemiBold); Text(String.format("%.1f %s", value, unit), fontWeight = FontWeight.Bold) }
        if (ci.size==2) Text(String.format("≈ %.1f – %.1f %s", ci[0], ci[1], unit), style = MaterialTheme.typography.bodySmall)
        Spacer(Modifier.height(6.dp))
    }
}

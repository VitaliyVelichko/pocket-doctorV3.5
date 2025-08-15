
package com.pocketdoctor.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

@Composable
fun TodayScreen() {
    val scope = rememberCoroutineScope()
    var email by remember { mutableStateOf(ApiConfig.email) }
    var password by remember { mutableStateOf(ApiConfig.password) }
    var overview by remember { mutableStateOf<DailyOverview?>(null) }
    var error by remember { mutableStateOf<String?>(null) }

    fun load() { scope.launch { try { overview = getDailyOverview() } catch (e: Exception) { error = e.message } } }
    LaunchedEffect(TokenStore.token) { if (TokenStore.isAuthenticated()) load() }

    Scaffold(topBar = { TopAppBar(title = { Text("Today") }) }) { padding ->
        LazyColumn(Modifier.fillMaxSize().padding(padding).padding(16.dp)) {
            if (!TokenStore.isAuthenticated()) {
                item {
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp)) {
                            Text("Авторизація", fontWeight = FontWeight.Bold)
                            OutlinedTextField(value = email, onValueChange = {email = it}, label={Text("Email")})
                            OutlinedTextField(value = password, onValueChange = {password = it}, label={Text("Пароль")})
                            Button(onClick = { scope.launch { try { TokenStore.token = login(email,password); load() } catch (e: Exception) { error = e.message } } }, modifier = Modifier.padding(top=8.dp)) { Text("Увійти") }
                        }
                    }
                }
            } else {
                item {
                    overview?.let { o ->
                        Card(Modifier.fillMaxWidth()) { Column(Modifier.padding(16.dp)) { Text("Readiness", fontWeight = FontWeight.Bold); Text("${o.readiness}%", fontWeight = FontWeight.Bold) } }
                        Spacer(Modifier.height(12.dp))
                        Row(Modifier.fillMaxWidth()) {
                            Card(Modifier.weight(1f)) { Column(Modifier.padding(16.dp)) { Text("Сон"); Text("${o.cards.sleep_hours ?: 0.0} год") } }
                            Spacer(Modifier.width(12.dp))
                            Card(Modifier.weight(1f)) { Column(Modifier.padding(16.dp)) { Text("Кроки"); Text("${o.cards.steps ?: 0}") } }
                        }
                        Spacer(Modifier.height(12.dp))
                        Row(Modifier.fillMaxWidth()) {
                            Card(Modifier.weight(1f)) { Column(Modifier.padding(16.dp)) { Text("HRV"); Text("${o.cards.hrv_ms_avg ?: 0.0} мс") } }
                            Spacer(Modifier.width(12.dp))
                            Card(Modifier.weight(1f)) { Column(Modifier.padding(16.dp)) { Text("SpO₂"); Text("${o.cards.spo2_avg ?: 0.0} %") } }
                        }
                        Spacer(Modifier.height(12.dp))
                        Card(Modifier.fillMaxWidth()) { Column(Modifier.padding(16.dp)) { Text("Дії на сьогодні", fontWeight = FontWeight.Bold); if (o.todayActions.isEmpty()) Text("Все гаразд!"); o.todayActions.forEach { a -> Text(a.title); a.tip?.let { Text(it, style = MaterialTheme.typography.bodySmall) } } } }
                    } ?: Text("Оновіть дані", style = MaterialTheme.typography.bodySmall)
                }
            }
            error?.let { e -> item { Text("Помилка: $e", color = MaterialTheme.colorScheme.error) } }
        }
    }
}

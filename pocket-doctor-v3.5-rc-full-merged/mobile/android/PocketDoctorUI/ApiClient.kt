
package com.pocketdoctor.ui

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL

object ApiConfig {
    @JvmStatic var baseUrl: String = "http://10.0.2.2:8000"
    @JvmStatic var email: String = "test@example.com"
    @JvmStatic var password: String = "demo1234"
}
object TokenStore { @JvmStatic var token: String? = null; @JvmStatic fun isAuthenticated() = !token.isNullOrBlank(); @JvmStatic fun logout() { token = null } }
suspend fun httpRequest(path:String, method:String="GET", token:String?=null, body:String?=null): String = withContext(Dispatchers.IO) {
    val url = URL(ApiConfig.baseUrl + path); val conn = (url.openConnection() as HttpURLConnection)
    conn.requestMethod = method; conn.setRequestProperty("Accept","application/json")
    if (!token.isNullOrBlank()) conn.setRequestProperty("Authorization","Bearer $token")
    if (body != null) { conn.doOutput = true; conn.setRequestProperty("Content-Type","application/json"); conn.outputStream.use{ it.write(body.toByteArray()) } }
    val code = conn.responseCode; val stream = if (code in 200..299) conn.inputStream else conn.errorStream
    val text = BufferedReader(InputStreamReader(stream)).use { it.readText() }
    if (code !in 200..299) throw Exception("HTTP $code: $text"); text
}
suspend fun login(email:String, password:String): String {
    val res = httpRequest("/v1/auth/login","POST", null, """{"email":"$email","password":"$password"}""")
    return JSONObject(res).getString("access_token")
}
data class DailyCards(val sleep_hours: Double?, val steps: Int?, val hrv_ms_avg: Double?, val spo2_avg: Double?, val vo2max_mlkgmin: Double?)
data class DailyAction(val type:String, val title:String, val tip:String?)
data class DailyOverview(val date:String, val cards: DailyCards, val readiness: Int, val todayActions: List<DailyAction>)
suspend fun getDailyOverview(): DailyOverview {
    val tok = TokenStore.token ?: throw Exception("Not auth")
    val obj = JSONObject(httpRequest("/v2/daily/overview","GET", tok, null))
    val c = obj.getJSONObject("cards")
    val cards = DailyCards(
        if (c.isNull("sleep_hours")) null else c.getDouble("sleep_hours"),
        if (c.isNull("steps")) null else c.getInt("steps"),
        if (c.isNull("hrv_ms_avg")) null else c.getDouble("hrv_ms_avg"),
        if (c.isNull("spo2_avg")) null else c.getDouble("spo2_avg"),
        if (c.isNull("vo2max_mlkgmin")) null else c.getDouble("vo2max_mlkgmin")
    )
    val actsArr = obj.getJSONArray("todayActions"); val acts = buildList {
        for (i in 0 until actsArr.length()) {
            val a = actsArr.getJSONObject(i); add(DailyAction(a.getString("type"), a.getString("title"), a.optString("tip",null)))
        }
    }
    return DailyOverview(obj.getString("date"), cards, obj.getInt("readiness"), acts)
}
data class TwinScenario(var weeks:Int=8, var plus_walk_min_per_day:Int=30, var weight_change_percent:Double=-5.0, var meditation_days_per_week:Int=3, var sleep_schedule_shift_min:Int=-30)
data class TwinPoint(val hrv_ms: Double, val vo2max: Double, val sleep_hours: Double, val resting_hr: Double)
data class TwinCI(val hrv_ms: List<Double>, val vo2max: List<Double>, val sleep_hours: List<Double>, val resting_hr: List<Double>)
data class TwinProjections(val point:TwinPoint, val ci50:TwinCI)
data class TwinResponse(val weeks:Int, val projections:TwinProjections, val notes: List<String>, val disclaimer:String)
suspend fun twinSimulate(s:TwinScenario): TwinResponse {
    val tok = TokenStore.token ?: throw Exception("Not auth")
    val body = JSONObject().put("weeks",s.weeks).put("plus_walk_min_per_day",s.plus_walk_min_per_day).put("weight_change_percent",s.weight_change_percent).put("meditation_days_per_week",s.meditation_days_per_week).put("sleep_schedule_shift_min",s.sleep_schedule_shift_min).toString()
    val o = JSONObject(httpRequest("/v2/twin/simulate","POST", tok, body))
    val pt = o.getJSONObject("projections").getJSONObject("point"); val ci = o.getJSONObject("projections").getJSONObject("ci50")
    val point = TwinPoint(pt.getDouble("hrv_ms"), pt.getDouble("vo2max"), pt.getDouble("sleep_hours"), pt.getDouble("resting_hr"))
    val ciModel = TwinCI(
        listOf(ci.getJSONArray("hrv_ms").getDouble(0), ci.getJSONArray("hrv_ms").getDouble(1)),
        listOf(ci.getJSONArray("vo2max").getDouble(0), ci.getJSONArray("vo2max").getDouble(1)),
        listOf(ci.getJSONArray("sleep_hours").getDouble(0), ci.getJSONArray("sleep_hours").getDouble(1)),
        listOf(ci.getJSONArray("resting_hr").getDouble(0), ci.getJSONArray("resting_hr").getDouble(1))
    )
    val notesArr = o.getJSONArray("notes"); val notes = buildList { for (i in 0 until notesArr.length()) add(notesArr.getString(i)) }
    return TwinResponse(o.getInt("weeks"), TwinProjections(point, ciModel), notes, o.getString("disclaimer"))
}

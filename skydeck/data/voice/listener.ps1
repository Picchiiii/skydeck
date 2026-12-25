# Listens to the microphone and speaks, with the speech engines built into Windows.
# Everything stays on this PC. skydeck/voice/engine.py starts this and reads its output.
#
# Input, one JSON object per line:  {"say": "text"}. The end of the input ends the script.
# Output, one JSON object per line: {"ready": "en-US"}, {"heard": "gear up", "confidence": 0.93},
#                                   {"error": "no_recognizer" or "no_microphone"}, {"end": true}
param(
    [Parameter(Mandatory)][string]$Grammar,  # SRGS file
    [string]$Language = "en-US",
    [string]$Wave = ""                       # Listen to a file instead, for tests
)
$ErrorActionPreference = "Stop"
$utf8 = New-Object System.Text.UTF8Encoding $false
$in = New-Object System.IO.StreamReader ([Console]::OpenStandardInput()), $utf8
$out = New-Object System.IO.StreamWriter ([Console]::OpenStandardOutput()), $utf8
$out.AutoFlush = $true
# "exit" would wait for the speech engine and the unfinished read of the input.
function Stop-Now { [System.Diagnostics.Process]::GetCurrentProcess().Kill() }
function Send-Line($data) { $out.WriteLine((ConvertTo-Json $data -Compress)) }

Add-Type -AssemblyName System.Speech
$installed = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
$chosen = $installed | Where-Object { $_.Culture.Name -eq $Language } | Select-Object -First 1
if (-not $chosen) { Send-Line @{ error = "no_recognizer" }; Stop-Now }

$ear = New-Object System.Speech.Recognition.SpeechRecognitionEngine $chosen
$commands = New-Object System.Speech.Recognition.Grammar $Grammar
$commands.Name = "commands"
$ear.LoadGrammar($commands)
# Takes everything that is not a command, so that chatter is not forced into one.
$other = New-Object System.Speech.Recognition.DictationGrammar
$other.Name = "other"
$other.Weight = 0.5
$ear.LoadGrammar($other)
$ear.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(350)
$ear.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(600)
try {
    if ($Wave) { $ear.SetInputToWaveFile($Wave) } else { $ear.SetInputToDefaultAudioDevice() }
} catch { Send-Line @{ error = "no_microphone" }; Stop-Now }

$mouth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$mouth.Rate = 1
if ($Wave) { $mouth.SetOutputToNull() }
Register-ObjectEvent $ear SpeechRecognized -SourceIdentifier heard
Register-ObjectEvent $ear RecognizeCompleted -SourceIdentifier stopped

$listening = $false
$waiting = New-Object System.Collections.Queue
$line = $in.ReadLineAsync()
Send-Line @{ ready = $chosen.Culture.Name }
while ($true) {
    foreach ($event in @(Get-Event)) {
        Remove-Event -EventIdentifier $event.EventIdentifier
        if ($event.SourceIdentifier -eq "stopped") {
            $listening = $false
            if ($Wave -and -not $waiting.Count) { Send-Line @{ end = $true }; Stop-Now }
        } elseif ($event.SourceIdentifier -eq "heard") {
            $result = $event.SourceEventArgs.Result
            Send-Line @{
                heard = $result.Text
                confidence = [Math]::Round($result.Confidence, 3)
                command = $result.Grammar.Name -eq "commands"
            }
        }
    }
    if ($line.IsCompleted) {
        if ($null -eq $line.Result) { break }
        $waiting.Enqueue((ConvertFrom-Json $line.Result).say)
        $line = $in.ReadLineAsync()
    }
    $speaking = "$($mouth.State)" -eq "Speaking"
    if ($waiting.Count -and -not $speaking) {
        # Not listening while speaking, or it would hear itself.
        if ($listening) { $ear.RecognizeAsyncCancel() }
        else { $mouth.SpeakAsync($waiting.Dequeue()) | Out-Null }
    } elseif (-not $speaking -and -not $listening) {
        $ear.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
        $listening = $true
    }
    Start-Sleep -Milliseconds 40
}
Stop-Now

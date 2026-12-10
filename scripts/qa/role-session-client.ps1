param(
    [Parameter(Mandatory)][string]$ExchangeDirectory,
    [Parameter(Mandatory)][guid]$Recipient,
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9][a-z0-9-]{0,63}$')][string]$Attempt,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{40}$')][string]$ExpectedSha,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{64}$')][string]$ExpectedCopy,
    [Parameter(Mandatory)][string]$ExpectedOrigin
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$utf8 = [Text.UTF8Encoding]::new($false)

function Publish-Json([string]$Path, [hashtable]$Document) {
    $temporary = Join-Path $directory ('.' + [guid]::NewGuid().ToString() + '.tmp')
    try {
        [IO.File]::WriteAllText($temporary, ($Document | ConvertTo-Json -Compress -Depth 12), $utf8)
        [IO.File]::Move($temporary, $Path)
    } finally {
        if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
    }
}

function Wait-Json([string]$Path, [datetime]$Deadline) {
    while ([datetime]::UtcNow -lt $Deadline) {
        if (Test-Path -LiteralPath $Path -PathType Leaf) {
            $entry = Get-Item -LiteralPath $Path -Force
            if (($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $entry.Length -gt 8192) {
                throw 'La respuesta del expediente no es un archivo de intercambio válido.'
            }
            return ([IO.File]::ReadAllText($Path, $utf8) | ConvertFrom-Json -AsHashtable)
        }
        Start-Sleep -Milliseconds 250
    }
    throw 'Venció la espera del expediente QA.'
}

function To-Base64Url([byte[]]$Bytes) {
    return [Convert]::ToBase64String($Bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

function Get-Mac([byte[]]$Secret, [string]$Purpose, [string]$Payload) {
    $algorithm = [Security.Cryptography.HMACSHA256]::new($Secret)
    try {
        return [Convert]::ToHexString($algorithm.ComputeHash($utf8.GetBytes($Purpose + '.' + $Payload))).ToLowerInvariant()
    } finally {
        $algorithm.Dispose()
    }
}

function Read-Envelope([hashtable]$Envelope, [byte[]]$Secret, [string]$Purpose) {
    if ($Envelope['payload'] -isnot [string] -or
        -not [StringComparer]::Ordinal.Equals([string]$Envelope['mac'], (Get-Mac $Secret $Purpose $Envelope['payload']))) {
        throw 'No se pudo acreditar la respuesta del expediente QA.'
    }
    return ($utf8.GetString([Convert]::FromBase64String($Envelope['payload'])) | ConvertFrom-Json -AsHashtable)
}

$folder = Get-Item -LiteralPath $ExchangeDirectory -Force
if (-not $folder.PSIsContainer -or ($folder.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Usa el directorio asignado del expediente privado.'
}
$directory = $folder.FullName
$sidType = [Security.Principal.SecurityIdentifier]
$user = [Security.Principal.WindowsIdentity]::GetCurrent().User
$acl = Get-Acl -LiteralPath $directory
$allowed = @($acl.GetAccessRules($true, $true, $sidType) |
    Where-Object AccessControlType -eq Allow |
    ForEach-Object { $_.IdentityReference.Value })
if ($acl.GetOwner($sidType).Value -ne $user.Value -or $user.Value -notin $allowed -or
    @($allowed | Where-Object { $_ -notin @($user.Value, 'S-1-5-18') }).Count) {
    throw 'La ACL efectiva del expediente debe pertenecer a la cuenta Windows actual y SYSTEM.'
}

$key = [Security.Cryptography.RSA]::Create(2048)
$secret = $null
try {
    $public = $key.ExportParameters($false)
    $n = To-Base64Url $public.Modulus
    $e = To-Base64Url $public.Exponent
    $fingerprint = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($utf8.GetBytes($n + '.' + $e))).ToLowerInvariant()
    $recipientId = $Recipient.ToString()
    Publish-Json (Join-Path $directory 'client.json') @{
        version = 1; recipient = $recipientId; attempt = $Attempt; n = $n; e = $e
    }
    [ordered]@{event='client-ready'; recipient=$recipientId; attempt=$Attempt; fingerprint=$fingerprint} |
        ConvertTo-Json -Compress

    $ticket = Wait-Json (Join-Path $directory 'offer.json') ([datetime]::UtcNow.AddMinutes(10))
    $secret = $key.Decrypt([Convert]::FromBase64String($ticket['permission']), [Security.Cryptography.RSAEncryptionPadding]::OaepSHA256)
    $offer = Read-Envelope $ticket $secret 'offer'
    if ($offer['version'] -ne 1 -or $offer['recipient'] -cne $recipientId -or $offer['attempt'] -cne $Attempt -or
        $offer['copy']['id'] -cne $ExpectedCopy -or $offer['copy']['sha'] -cne $ExpectedSha -or
        $offer['origin'] -cne $ExpectedOrigin) {
        throw 'El permiso corresponde a otro titular, intento, origen o copia.'
    }
    $expires = [DateTimeOffset]::FromUnixTimeSeconds([long]$offer['expires_at']).UtcDateTime
    if ([datetime]::UtcNow -ge $expires) { throw 'Venció el permiso del expediente QA.' }
    [ordered]@{event='ready'; case=$offer['case']; copy=$offer['copy']; origin=$offer['origin'];
        scope=$offer['scope']; actions=$offer['actions']; state=$offer['ready']} | ConvertTo-Json -Compress -Depth 12

    $sequence = 1
    while ($null -ne ($action = [Console]::ReadLine())) {
        $action = $action.Trim()
        if ($action -cnotin $offer['actions']) {
            [ordered]@{event='rejected'; reason='Acción fuera del permiso de este intento.'} | ConvertTo-Json -Compress
            continue
        }
        if ([datetime]::UtcNow -ge $expires) { throw 'Venció el permiso del expediente QA.' }
        $id = [guid]::NewGuid().ToString()
        $request = @{
            version=1; channel=$offer['channel']; sequence=$sequence; id=$id; action=$action
        }
        $payload = [Convert]::ToBase64String($utf8.GetBytes(($request | ConvertTo-Json -Compress)))
        Publish-Json (Join-Path $directory "request-$sequence.json") @{
            payload=$payload; mac=(Get-Mac $secret 'request' $payload)
        }
        $reply = Read-Envelope (Wait-Json (Join-Path $directory "response-$sequence.json") $expires) $secret 'response'
        if ($reply['channel'] -cne $offer['channel'] -or $reply['id'] -cne $id -or
            $reply['sequence'] -ne $sequence -or $reply['action'] -cne $action) {
            throw 'La respuesta no corresponde a la acción de este intento.'
        }
        [ordered]@{event=$reply['event']; action=$action; copy=$reply['copy'];
            result=$reply['result']; reason=$reply['reason']} | ConvertTo-Json -Compress -Depth 12
        if ($reply['event'] -ceq 'closed') { break }
        $sequence++
    }
} finally {
    if ($null -ne $secret) { [Array]::Clear($secret, 0, $secret.Length) }
    $key.Dispose()
}

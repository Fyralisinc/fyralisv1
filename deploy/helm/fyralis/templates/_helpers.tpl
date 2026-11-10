{{- define "fyralis.resourceName" -}}
{{- if contains "." .root.Release.Name -}}
{{- fail "Fyralis release names containing dots are not supported" -}}
{{- end -}}
{{- $base := printf "%s-%s" .root.Release.Name .root.Chart.Name -}}
{{- $full := printf "%s-%s" $base .suffix -}}
{{- if le (len $full) 63 -}}
{{- $full | trimSuffix "-" -}}
{{- else -}}
{{- $maximumBaseLength := int (sub 45 (len .suffix)) -}}
{{- if lt $maximumBaseLength 1 -}}
{{- fail "resource suffix is too long for a collision-resistant Kubernetes name" -}}
{{- end -}}
{{- $shortBase := $base | trunc $maximumBaseLength | trimSuffix "-" -}}
{{- $identityHash := $full | sha256sum | trunc 16 -}}
{{- printf "%s-%s-%s" $shortBase $identityHash .suffix | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "fyralis.labels" -}}
app.kubernetes.io/name: {{ .Chart.Name | quote }}
app.kubernetes.io/instance: {{ .Release.Name | quote }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service | quote }}
{{- end -}}

{{- define "fyralis.selectorLabels" -}}
app.kubernetes.io/name: {{ .Chart.Name | quote }}
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end -}}

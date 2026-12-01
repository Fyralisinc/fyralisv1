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

{{- define "fyralis.notionWebhookAssertions" -}}
{{- if .Values.notionWebhookSetup.enabled -}}
{{- if or (not .Values.sourceOnboarding.enabled) (not .Values.roles.webhookApi.enabled) (not .Values.gates.sourceIntake) (lt (int .Values.roles.webhookApi.replicas) 1) .Values.gates.think .Values.gates.routeRelease -}}
{{- fail "notionWebhookSetup requires active sourceOnboarding/webhookApi and disabled Think/routeRelease" -}}
{{- end -}}
{{- if or (ne .Values.sourceOnboarding.stateClaimName .Values.roles.webhookApi.runtime.stateClaimName) (ne .Values.sourceOnboarding.configMapName .Values.roles.webhookApi.runtime.sourceOnboardingConfigMapName) (ne .Values.sourceOnboarding.configMapKey .Values.roles.webhookApi.runtime.sourceOnboardingConfigMapKey) -}}
{{- fail "notionWebhookSetup requires the same source onboarding configuration and state claim" -}}
{{- end -}}
{{- range concat .Values.sourceOnboarding.credentialSecrets .Values.roles.webhookApi.runtime.credentialSecrets -}}
{{- if eq .name $.Values.notionWebhookSetup.signingSecretName -}}
{{- fail "notionWebhookSetup signing Secret must be dedicated, outside credentialSecrets" -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{- define "fyralis.notionAppAssertions" -}}
{{- if .Values.notionAppSetup.enabled -}}
{{- if or (not .Values.sourceOnboarding.enabled) (not .Values.roles.pollBackfill.enabled) (not .Values.gates.sourceIntake) (lt (int .Values.roles.pollBackfill.replicas) 1) .Values.gates.think .Values.gates.routeRelease -}}
{{- fail "notionAppSetup requires active sourceOnboarding/pollBackfill and disabled Think/routeRelease" -}}
{{- end -}}
{{- if or (ne .Values.sourceOnboarding.stateClaimName .Values.roles.pollBackfill.runtime.stateClaimName) (ne .Values.sourceOnboarding.configMapName .Values.roles.pollBackfill.runtime.sourceOnboardingConfigMapName) (ne .Values.sourceOnboarding.configMapKey .Values.roles.pollBackfill.runtime.sourceOnboardingConfigMapKey) -}}
{{- fail "notionAppSetup requires the same onboarding configuration and receipt state claim" -}}
{{- end -}}
{{- range concat .Values.sourceOnboarding.credentialSecrets .Values.roles.pollBackfill.runtime.credentialSecrets .Values.sourceOnboarding.environmentSecrets .Values.roles.pollBackfill.runtime.environmentSecrets -}}
{{- if eq .name $.Values.notionAppSetup.secretName -}}
{{- fail "notionAppSetup requires a dedicated Secret outside token/environment credentials" -}}
{{- end -}}
{{- end -}}
{{- if and .Values.notionWebhookSetup.enabled (or (eq .Values.notionAppSetup.secretName .Values.notionWebhookSetup.signingSecretName) (ne .Values.notionAppSetup.apiServerCidr .Values.notionWebhookSetup.apiServerCidr)) -}}
{{- fail "notionAppSetup requires a dedicated Secret and the same bounded API endpoint" -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{- define "fyralis.miroAppAssertions" -}}
{{- if .Values.miroAppSetup.enabled -}}
{{- if or (not .Values.sourceOnboarding.enabled) (not .Values.roles.pollBackfill.enabled) (not .Values.gates.sourceIntake) (lt (int .Values.roles.pollBackfill.replicas) 1) .Values.gates.think .Values.gates.routeRelease -}}
{{- fail "miroAppSetup requires active onboarding/poll and disabled Think/routeRelease" -}}
{{- end -}}
{{- if or (ne .Values.sourceOnboarding.stateClaimName .Values.roles.pollBackfill.runtime.stateClaimName) (ne .Values.sourceOnboarding.configMapName .Values.roles.pollBackfill.runtime.sourceOnboardingConfigMapName) (ne .Values.sourceOnboarding.configMapKey .Values.roles.pollBackfill.runtime.sourceOnboardingConfigMapKey) -}}
{{- fail "miroAppSetup requires the same configuration and receipt PVC" -}}
{{- end -}}
{{- if eq .Values.miroAppSetup.secretName .Values.miroAppSetup.tokenSecretName -}}
{{- fail "miroAppSetup requires distinct app and token Secrets" -}}
{{- end -}}
{{- range $credentials := list .Values.sourceOnboarding.credentialSecrets .Values.roles.pollBackfill.runtime.credentialSecrets -}}
{{- $matches := 0 -}}
{{- range $credentials -}}
{{- if eq .name $.Values.miroAppSetup.secretName -}}
{{- fail "miroAppSetup app Secret must be dedicated outside credentialSecrets" -}}
{{- end -}}
{{- if eq .name $.Values.miroAppSetup.tokenSecretName -}}
{{- $matches = add $matches 1 -}}
{{- if or (ne .key $.Values.miroAppSetup.tokenSecretKey) (ne .mountPath (printf "/var/run/secrets/fyralis/sources/miro/%s" $.Values.miroAppSetup.tokenSecretKey)) -}}
{{- fail "miroAppSetup requires the exact token key and directory projection path" -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- if ne (int $matches) 1 -}}
{{- fail "miroAppSetup requires exactly one token credential target for onboarding and poll" -}}
{{- end -}}
{{- end -}}
{{- range concat .Values.sourceOnboarding.environmentSecrets .Values.roles.pollBackfill.runtime.environmentSecrets -}}
{{- if or (eq .name $.Values.miroAppSetup.secretName) (eq .name $.Values.miroAppSetup.tokenSecretName) -}}
{{- fail "miroAppSetup targets must be distinct from environment credentials" -}}
{{- end -}}
{{- end -}}
{{- if and .Values.notionAppSetup.enabled (or (eq .Values.miroAppSetup.secretName .Values.notionAppSetup.secretName) (eq .Values.miroAppSetup.tokenSecretName .Values.notionAppSetup.secretName) (ne .Values.miroAppSetup.apiServerCidr .Values.notionAppSetup.apiServerCidr)) -}}
{{- fail "Miro/Notion app profiles require distinct Secrets and the same bounded API host" -}}
{{- end -}}
{{- if and .Values.notionWebhookSetup.enabled (or (eq .Values.miroAppSetup.secretName .Values.notionWebhookSetup.signingSecretName) (eq .Values.miroAppSetup.tokenSecretName .Values.notionWebhookSetup.signingSecretName) (ne .Values.miroAppSetup.apiServerCidr .Values.notionWebhookSetup.apiServerCidr)) -}}
{{- fail "Miro app and Notion signing profiles require distinct Secrets and the same API host" -}}
{{- end -}}
{{- end -}}
{{- end -}}

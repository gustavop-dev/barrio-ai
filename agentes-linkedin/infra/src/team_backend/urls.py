from . import perfil_views as pv
from django.urls import path
from . import empleo_mcp
from . import views
from . import operador_views as op
from . import oficina_views as of
from . import linkedin_views as li
from . import conexion_views as cx
from . import editorial_views as ed
from . import red_views as rd
from . import resultados_views as rs
from . import comprador_views as cb
from . import rediseno_views as rv
from . import capturas_views as cv
from . import movil_views as mv
from .grafo_views import EquipoGrafo
from .orquestacion_views import CycleDecision
from . import revision_views as rm
from . import referentes_views as refs
from .comunidad_views import Community, WithdrawSource
from . import estrategia_views as es
from . import identidad_views as iv
from . import empleo_views as em
urlpatterns=[
 path('empleo/ofertas',em.Offers.as_view()),
 path('empleo/ofertas/<uuid:oid>/decision',em.OfferDecision.as_view()),
 path('empleo/postulaciones',em.Applications.as_view()),
 path('empleo/postulaciones/<uuid:aid>',em.ApplicationDetail.as_view()),
 path('empleo/postulaciones/<uuid:aid>/decision',em.ApplicationDecision.as_view()),
 path('empleo/postulaciones/<uuid:aid>/seguimiento',em.ApplicationTracking.as_view()),
 path('empleo/postulaciones/<uuid:aid>/verificacion',em.ApplicationView.as_view()),path('empleo/pantalla/permitir',em.ViewAllowed.as_view()),
 path('empleo/curriculums',em.Resumes.as_view()),
 path('empleo/curriculums/<uuid:rid>/archivo',em.ResumeFile.as_view()),
 path('empleo/resumen',em.Summary.as_view()),
 path('empleo/entrevistas',em.Interviews.as_view()),
 path('empleo/mcp',empleo_mcp.endpoint),
 path('referentes/revisiones',refs.Reviews.as_view()),
 path('referentes/analisis',refs.Analysis.as_view()),
 path('referentes/main-inicial',refs.InitialMain.as_view()),
 path('referentes/cambios/<uuid:cid>/decidir',refs.ChangeDecision.as_view()),
 path('referentes/experimentos/<uuid:eid>/decidir',refs.ExperimentDecision.as_view()),
 path('comunidad',Community.as_view()),
 path('comunidad/fuentes/<uuid:sid>/retirar',WithdrawSource.as_view()),
 path('equipo/grafo',EquipoGrafo.as_view()),
 path('equipo/ciclos/<uuid:cid>/decision',CycleDecision.as_view()),
 path('status',views.Status.as_view()),path('search',views.Search.as_view()),
 path('units',views.Units.as_view()),path('units/<str:uid>',views.UnitDetail.as_view()),
 path('sources/<path:key>',views.SourceDetail.as_view()),
 path('runs',views.Runs.as_view()),path('runs/<uuid:rid>',views.RunDetail.as_view()),
 path('runs/<uuid:rid>/cancel',views.CancelRun.as_view()),
 path('memory',views.Memory.as_view()),path('memory/proposals',views.ProposeMemory.as_view()),
 path('memory/<uuid:mid>/confirm',views.ConfirmMemory.as_view()),
 path('integrity',views.Integrity.as_view()),path('audit',views.Audit.as_view()),
 # Account operator (DESC-04, INT-02, INT-03, ADM-04/05).
 # Self-hosted office PWA (oficina/CONTRATO-API.md).
 # Organizaciones, phase 7: her profile and her voice, and the organization for its admin.
 path('yo/perfil',iv.Profile.as_view()),path('yo/voz',iv.Voice.as_view()),path('yo/voz/proponer',iv.VoicePropose.as_view()),
 path('yo/voz/decidir',iv.VoiceDecide.as_view()),path('organizacion',iv.OrganizationView.as_view()),
 path('yo',of.Yo.as_view()),path('auth/session',of.session_view),path('auth/login',of.login_view),path('auth/logout',of.logout_view),
 path('operador/overview',of.Overview.as_view()),path('operador/control',of.Control.as_view()),
 path('operador/feed',of.Feed.as_view()),path('oficina/actividad',of.Actividad.as_view()),path('oficina/eventos',of.Eventos.as_view()),
 path('push/key',of.PushKey.as_view()),path('push/subscriptions',of.PushSubscriptions.as_view()),
 path('push/unsubscribe',of.PushUnsubscribe.as_view()),path('push/test',of.PushTest.as_view()),
 # Official LinkedIn API: member OAuth and token status (docs/publicacion-diaria.md).
 path('linkedin/oauth/start',li.OAuthStart.as_view()),path('linkedin/oauth/callback',li.oauth_callback),
 path('linkedin/status',li.Status.as_view()),
 path('red/contacts',rd.Contacts.as_view()),path('red/contacts/<uuid:cid>',rd.ContactDetail.as_view()),
 path('red/contacts/<uuid:cid>/discard',rd.ContactDiscard.as_view()),path('red/contacts/<uuid:cid>/encaja',rd.ContactConfirmFit.as_view()),path('red/summary',rd.Summary.as_view()),
 path('red/invitaciones-pendientes',rd.OldInvitations.as_view()),
 # Resultados: own-post and audience metrics against the previous period (docs/metricas-resultados.md).
 path('resultados',rs.Resultados.as_view()),
 # LinkedIn's own analytics of the directo account, from stored imports only (docs/metricas-resultados.md).
 path('resultados/analitica',rs.Analitica.as_view()),
 # The buyer's funnel: chosen → warmed → invited → accepted → message → replied → interested → meeting (docs/plan-outbound.md).
 path('resultados/embudo-comprador',rs.EmbudoComprador.as_view()),
 # Phase 6 of the buyer's system: Cal.com's webhook, «Agendó», the referral, unmatched bookings, the lead handoff and the
 # weekly reading (docs/plan-outbound.md; oficina/CONTRATO-API.md «Comprador»).
 path('comprador/calcom/webhook',cb.CalcomWebhook.as_view()),
 path('comprador/respuestas/<uuid:did>/agendo',cb.ReplyBooked.as_view()),
 path('comprador/respuestas/<uuid:did>/referido',cb.ReplyReferral.as_view()),
 path('comprador/reservas/<uuid:bid>/emparejar',cb.BookingMatch.as_view()),
 path('comprador/entregas',cb.Handoffs.as_view()),path('comprador/entregas/<uuid:hid>',cb.HandoffDetail.as_view()),
 path('comprador/entregas/<uuid:hid>/oportunidad',cb.HandoffOpportunity.as_view()),
 path('comprador/lectura-semanal',cb.WeeklyReading.as_view()),
 path('perfil/<uuid:pid>',pv.Detail.as_view()),path('perfil/<uuid:pid>/decision',pv.Decision.as_view()),
 path('perfil/<uuid:pid>/documento',pv.Document.as_view()),path('perfil/<uuid:pid>/assets/<uuid:aid>',pv.Asset.as_view()),
 path('perfil/<uuid:pid>/descarga',pv.DownloadTicket.as_view()),path('perfil/<uuid:pid>/descarga/<str:token>',pv.Download.as_view()),
 path('tu-turno',rv.TuTurno.as_view()),path('tu-turno/vistos',rv.TuTurnoSeen.as_view()),
 path('notificaciones',rv.Notifications.as_view()),path('notificaciones/leer',rv.NotificationsRead.as_view()),path('preguntas',rv.Questions.as_view()),
 path('preguntas/<uuid:qid>/responder',rv.QuestionAnswer.as_view()),path('preguntas/<uuid:qid>/no-compartir',rv.QuestionDecline.as_view()),
 path('preguntas/<uuid:qid>/deshacer',rv.QuestionUndo.as_view()),path('preguntas/<uuid:qid>/mas-tarde',rv.QuestionPostpone.as_view()),
 path('memoria/hechos',rv.Facts.as_view()),path('memoria/hechos/<str:key>/corregir',rv.FactCorrect.as_view()),
 path('memoria/hechos/<str:key>/retirar',rv.FactRetire.as_view()),path('orientacion',rv.OrientationView.as_view()),
 path('oportunidades',rv.Opportunities.as_view()),path('oportunidades/<uuid:oid>',rv.OpportunityDetail.as_view()),
 path('actividad',rv.Activity.as_view()),path('calendario',rv.Calendar.as_view()),path('ajustes',rv.Settings.as_view()),
 # The weekly GASP plan (docs/plan-estrategia-semanal.md): its days, Gustavo's changes and a paid re-plan.
 path('estrategia/semana',es.Week.as_view()),path('estrategia/dias/<str:day>',es.Day.as_view()),
 path('estrategia/mover',es.Swap.as_view()),path('estrategia/planear',es.Plan.as_view()),
 path('red/contacts/<uuid:cid>/notas',rd.ContactNotes.as_view()),
 path('red/contacts/<uuid:cid>/liberar',rd.ContactRelease.as_view()),path('red/contacts/<uuid:cid>/pasar',rd.ContactPass.as_view()),
 path('red/contacts/<uuid:cid>/reasignar',rd.ContactReassign.as_view()),
 path('operador/referents/<uuid:rid>',op.ReferentDetail.as_view()),
 # Daily own publication: editorial calendar and pieces (CONT-01..07, CONT-09).
 path('editorial/calendar',ed.Calendar.as_view()),path('editorial/pieces/<uuid:pid>',ed.PieceDetail.as_view()),
 path('editorial/plan',ed.Plan.as_view()),
 path('editorial/pieces/<uuid:pid>/images/<uuid:iid>',ed.PieceImageFile.as_view()),
    path('editorial/pieces/<uuid:pid>/images/<uuid:iid>/descartada',ed.PieceRejectedImageFile.as_view()),
 path('editorial/pieces/<uuid:pid>/document',ed.PieceDocument.as_view()),
 path('editorial/pieces/<uuid:pid>/desestimar',ed.PieceOverride.as_view()),
 # Capture button and Galería (docs/capturas-galeria.md): private files, authenticated streaming only.
 path('capturas',cv.Captures.as_view()),path('capturas/<uuid:cid>',cv.CaptureDetail.as_view()),
 path('capturas/<uuid:cid>/audio',cv.CaptureAudio.as_view()),
 path('capturas/<uuid:cid>/fecha',cv.CaptureDay.as_view()),
 path('galeria',cv.Gallery.as_view()),path('galeria/<uuid:pid>',cv.PhotoDetail.as_view()),
 path('galeria/<uuid:pid>/imagen',cv.PhotoImage.as_view()),path('ajustes/preferencias',cv.Preferences.as_view()),
 path('operador/accounts',op.Accounts.as_view()),
 path('operador/accounts/<uuid:aid>/check',op.AccountCheck.as_view()),
 path('operador/accounts/<uuid:aid>/pause',op.AccountPause.as_view()),
 path('operador/accounts/<uuid:aid>/conexion',cx.AccountLogin.as_view()),
 path('operador/conexiones/<uuid:lid>',cx.LoginDetail.as_view()),
 path('operador/conexiones/<uuid:lid>/enlace',cx.LoginLink.as_view()),
 path('operador/conexiones/<uuid:lid>/cancelar',cx.LoginCancel.as_view()),
 path('linkedin/pantalla/entrar',cx.enter),path('linkedin/pantalla/permitir',cx.allow),
 path('operador/referents',op.Referents.as_view()),
 path('operador/observe',op.Observe.as_view()),
 path('operador/posts',op.Posts.as_view()),
 path('operador/posts/<uuid:pid>/propose-comment',op.ProposeComment.as_view()),
 path('operador/actions',op.Actions.as_view()),
 path('operador/actions/<uuid:pid>',op.ActionDetail.as_view()),
 path('operador/actions/<uuid:pid>/revise',op.ActionRevise.as_view()),
 path('operador/actions/<uuid:pid>/approve',op.ActionApprove.as_view()),
 path('operador/actions/<uuid:pid>/reject',op.ActionReject.as_view()),
 path('operador/actions/<uuid:pid>/execute',op.ActionExecute.as_view()),
 path('operador/actions/<uuid:pid>/reconcile',op.ActionReconcile.as_view()),
 path('operador/actions/<uuid:pid>/resolve',op.ActionResolve.as_view()),
 # Inbox (docs/conversaciones-inbox.md): read-only; Gustavo closes the Tu turno card of a conversation.
 path('conversaciones/<uuid:cid>/cerrar',rv.ConversationClose.as_view()),
 # INT-04 (docs/funcionalidades/respuestas.md): Gustavo closes the «Mensaje sugerido» card; the team never sends it.
 path('respuestas/<uuid:cid>/mensaje',rv.SuggestedMessageClose.as_view()),
 # Weekly results summary of analista_barrio_resultados (docs/resumen-semanal.md).
 path('resultados/resumen-semanal',rs.WeeklySummaries.as_view()),path('resultados/resumen-semanal/generar',rs.WeeklySummaryGenerate.as_view()),
 path('resultados/resumen-semanal/<uuid:sid>',rs.WeeklySummaryDetail.as_view()),
 path('resultados/resumen-semanal/<uuid:sid>/visto',rs.WeeklySummarySeen.as_view()),
 path('resultados/resumen-semanal/<uuid:sid>/aplicar',rs.WeeklySummaryApply.as_view()),
 path('resultados/resumen-semanal/<uuid:sid>/descartar',rs.WeeklySummaryDiscard.as_view()),
 path('resultados/resumen-semanal/<uuid:sid>/deshacer',rs.WeeklySummaryUndo.as_view()),
 # Mobile app (docs/app-movil-backend.md): device-token login (a human session without CSRF) and Expo push.
 path('auth/token',mv.TokenIssue.as_view()),path('auth/token/revocar',mv.TokenRevoke.as_view()),
 path('auth/dispositivos',mv.Devices.as_view()),path('auth/dispositivos/<uuid:did>',mv.DeviceDetail.as_view()),
 path('push/expo',mv.ExpoPush.as_view()),
 # Client error reports of the app (CONTRATO-API.md «Errores del cliente»): metadata only, logged and kept.
 path('app/errores',mv.ClientErrors.as_view()),
 # Monthly review of analista_barrio_resultados: up to three strategy changes, each decided apart (revision-mensual.md).
 path('resultados/revision-mensual',rm.MonthlyReviews.as_view()),path('resultados/revision-mensual/generar',rm.MonthlyReviewGenerate.as_view()),
 path('resultados/revision-mensual/<uuid:rid>',rm.MonthlyReviewDetail.as_view()),
 path('resultados/revision-mensual/<uuid:rid>/visto',rm.MonthlyReviewSeen.as_view()),
 path('resultados/revision-mensual/cambios/<uuid:cid>/aprobar',rm.StrategyChangeApprove.as_view()),
 path('resultados/revision-mensual/cambios/<uuid:cid>/editar',rm.StrategyChangeApprove.as_view(require_text=True)),
 path('resultados/revision-mensual/cambios/<uuid:cid>/rechazar',rm.StrategyChangeReject.as_view()),
 path('resultados/revision-mensual/cambios/<uuid:cid>/revertir',rm.StrategyChangeRevert.as_view()),
]

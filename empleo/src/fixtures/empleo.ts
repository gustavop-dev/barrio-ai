import type { CurriculumWire, EntrevistaWire, OfertaWire, PostulacionWire, Question } from '../api/empleo';
// Todas las personas y empresas son inventadas. Las fechas se mueven con la demo.
// Con la forma exacta que envía el servidor (team_backend/empleo_views.py), para que la demo ejercite los adaptadores.
const CUENTA = 'cuenta-demo';
export function fixtures(now = Date.now()) {
  const date = (days: number) => new Date(now + days * 86_400_000).toISOString();
  /** A una hora local de otro día: las entrevistas de ejemplo caen en horas de oficina, no a la hora en que se abre la demo. */
  const at = (days: number, hour: number, minute = 0) => {
    const day = new Date(now);
    day.setDate(day.getDate() + days);
    day.setHours(hour, minute, 0, 0);
    return day.toISOString();
  };
  const curriculums: CurriculumWire[] = [
    {
      id: 'cv-demo',
      cuenta: CUENTA,
      nombre: 'Perfil de ejemplo',
      idioma: 'es',
      cargos: [],
      en_linkedin: true,
      creado_en: date(-3),
      archivo: '/demo/curriculum.pdf',
    },
  ];
  const oferta = (o: Partial<OfertaWire> & Pick<OfertaWire, 'id' | 'titulo' | 'empresa'>): OfertaWire => ({
    cuenta: CUENTA,
    ubicacion: '',
    enlace: 'https://www.linkedin.com/jobs/',
    descripcion: '',
    modalidad: '',
    salario: '',
    salario_minimo: null,
    salario_maximo: null,
    idioma: 'en',
    elegibilidad: 'apta',
    motivos: [],
    estado: 'nueva',
    canal: '',
    enlace_postulacion: '',
    plataforma: '',
    vista_por_primera_vez: date(0),
    publicada_en: null,
    ...o,
  });
  const postulacion = (
    p: Partial<PostulacionWire> & Pick<PostulacionWire, 'id' | 'oferta' | 'estado'>,
  ): PostulacionWire => ({
    cuenta: CUENTA,
    canal: 'linkedin',
    curriculum: null,
    respuestas: [],
    preguntas_pendientes: [],
    motivo_parada: '',
    creada_en: date(-1),
    actualizada_en: date(0),
    aprobada_en: null,
    enviada_en: null,
    intento_envio_en: null,
    envio: {},
    ...p,
  });
  const ofertas: OfertaWire[] = [
    oferta({
      id: 'o-ideal',
      titulo: 'Diseñador de producto',
      empresa: 'Estudio Horizonte (ejemplo)',
      ubicacion: 'Colombia (En remoto)',
      salario: '30K USD/año - 60K USD/año',
      elegibilidad: 'apta',
      motivos: ['abierta_a_latinoamerica', 'salario_ideal'],
      canal: 'linkedin',
    }),
    oferta({
      id: 'o-paso',
      titulo: 'Líder de diseño',
      empresa: 'Nube Clara (ejemplo)',
      ubicacion: 'Estados Unidos (En remoto)',
      elegibilidad: 'dudosa',
      motivos: ['sin_senal'],
      canal: 'externa',
      enlace_postulacion: 'https://example.com/empleo/lider-de-diseno',
      plataforma: 'greenhouse',
    }),
    oferta({
      id: 'o-extra',
      titulo: 'Diseño UX · medio tiempo',
      empresa: 'Taller Semilla (ejemplo)',
      ubicacion: 'Latinoamérica (En remoto)',
      salario: '25 USD/h',
      elegibilidad: 'apta',
      motivos: ['latinoamerica', 'por_horas_o_contrato'],
      canal: 'externa',
      vista_por_primera_vez: date(-1),
      estado: 'guardada',
    }),
    oferta({
      id: 'o-no',
      titulo: 'Diseño presencial',
      empresa: 'Faro Norte (ejemplo)',
      ubicacion: 'Madrid',
      elegibilidad: 'no_apta',
      motivos: ['no_remota', 'pide_ciudadania_o_permiso'],
      vista_por_primera_vez: date(-1),
    }),
    oferta({
      id: 'o-sin-leer',
      titulo: 'Diseñador de servicios',
      empresa: 'Puente Azul (ejemplo)',
      ubicacion: 'Estados Unidos (En remoto)',
      elegibilidad: 'sin_leer',
    }),
  ];
  const postulaciones: PostulacionWire[] = [
    postulacion({
      id: 'p-lista',
      oferta: ofertas[0]!,
      estado: 'lista',
      curriculum: curriculums[0]!,
      respuestas: [
        {
          pregunta: 'experiencia-producto',
          texto: '¿Cuántos años de experiencia tienes en producto?',
          tipo: 'number',
          respuesta: '3',
          fuente: 'empleo.anios.producto',
          certeza: 1,
        },
        {
          pregunta: 'follow-company',
          texto: 'Seguir a la empresa',
          tipo: 'checkbox',
          respuesta: 'false',
          fuente: 'regla:no_seguir_empresa',
          certeza: 1,
        },
      ],
    }),
    postulacion({
      id: 'p-pregunta',
      oferta: ofertas[1]!,
      estado: 'esperando_miembro',
      canal: 'externa',
      preguntas_pendientes: ['q-equipo'],
      motivo_parada: 'Faltan tus respuestas.',
    }),
    postulacion({
      id: 'p-entrevista',
      oferta: ofertas[2]!,
      estado: 'entrevista',
      canal: 'externa',
      curriculum: curriculums[0]!,
      actualizada_en: date(-1),
      enviada_en: date(-2),
    }),
  ];
  // Procesos que ya salieron, para la hoja de seguimiento.
  postulaciones.push(
    postulacion({
      id: 'p-oferta',
      oferta: oferta({ id: 'o-oferta', titulo: 'Diseñador de producto sénior', empresa: 'Río Abierto (ejemplo)', ubicacion: 'Estados Unidos (En remoto)', salario: '70K USD/año - 90K USD/año', estado: 'postulada' }),
      estado: 'oferta',
      enviada_en: date(-18),
      actualizada_en: date(-1),
      seguimiento: { salario_conversado: '82K USD/año', proximo_paso: 'Responder la oferta antes del viernes', notas: 'Incluye 20 días de vacaciones.' },
    }),
    postulacion({
      id: 'p-enviada',
      oferta: oferta({ id: 'o-enviada', titulo: 'Diseñador UX/UI', empresa: 'Casa Lumen (ejemplo)', ubicacion: 'Latinoamérica (En remoto)', estado: 'postulada' }),
      estado: 'enviada',
      enviada_en: date(-3),
    }),
    postulacion({
      id: 'p-rechazada',
      oferta: oferta({ id: 'o-rechazada', titulo: 'Diseñador de servicios', empresa: 'Puente Sur (ejemplo)', ubicacion: 'Colombia (Híbrido)', salario: '9M COP/mes', estado: 'postulada' }),
      estado: 'rechazada',
      enviada_en: date(-25),
      actualizada_en: date(-10),
      seguimiento: { salario_conversado: '', proximo_paso: '', notas: 'Buscaban a alguien presencial.' },
    }),
  );
  const preguntas: Question[] = [
    {
      id: 'q-equipo',
      kind: 'ask',
      agent: 'postulaciones',
      agent_label: 'Postulaciones',
      question: '¿Has acompañado o liderado a otros diseñadores?',
      purpose: 'Completar tu postulación a Nube Clara.',
      answer_type: 'text',
      options: [],
      memory_key: 'empleo.liderazgo',
      proposed_value: null,
      suggested_public: false,
      deadline: null,
      postponed_until: null,
      pending: true,
      expired: false,
      origin: 'memoria',
      state: 'open',
      answer: '',
      public_use: null,
      answered_at: null,
      created_at: date(0),
    },
  ];
  const entrevistas: EntrevistaWire[] = [
    {
      id: 'e-demo',
      postulacion: 'p-entrevista',
      cuando: at(1, 10),
      etapa: 'Primera conversación',
      con_quien: 'Equipo de Taller Semilla',
      notas: 'Preparar dos ejemplos de proyectos.',
      resultado: '',
      creada_en: date(-1),
      oferta: { titulo: 'Diseño UX · medio tiempo', empresa: 'Taller Semilla (ejemplo)' },
      enlace_reunion: 'https://meet.google.com/ejemplo-demo',
      evento_calendario: 'https://calendar.google.com/calendar/event?eid=ejemplo',
      correos: [
        {
          id: 'm-2',
          de: 'Talento · Taller Semilla',
          asunto: 'Confirmada: primera conversación',
          recibido_en: new Date(now - 3 * 3_600_000).toISOString(),
          extracto: 'Te esperamos mañana. Adjuntamos el enlace de la videollamada.',
          enlace: 'https://mail.google.com/mail/u/0/#inbox/ejemplo-2',
        },
        {
          id: 'm-1',
          de: 'Talento · Taller Semilla',
          asunto: 'Nos gustaría conversar contigo',
          recibido_en: date(-1),
          extracto: 'Revisamos tu perfil y queremos conocerte. ¿Qué horarios te sirven esta semana?',
          enlace: 'https://mail.google.com/mail/u/0/#inbox/ejemplo-1',
        },
      ],
    },
    {
      id: 'e-sin-fecha',
      postulacion: 'p-entrevista',
      cuando: '',
      etapa: 'Entrevista técnica',
      con_quien: '',
      notas: '',
      resultado: '',
      creada_en: date(0),
      oferta: { titulo: 'Diseñador de producto', empresa: 'Estudio Horizonte (ejemplo)' },
      correos: [
        {
          id: 'm-3',
          de: 'Personas · Estudio Horizonte',
          asunto: 'Pasaste a la entrevista técnica',
          recibido_en: new Date(now - 40 * 60_000).toISOString(),
          extracto: 'Felicitaciones. Elige un horario en el enlace para agendar la siguiente etapa.',
          enlace: 'https://mail.google.com/mail/u/0/#inbox/ejemplo-3',
        },
      ],
    },
    {
      id: 'e-hecha',
      postulacion: 'p-entrevista',
      cuando: at(-2, 15, 30),
      etapa: 'Llamada inicial',
      con_quien: 'Reclutadora de Nube Clara',
      notas: '',
      resultado: 'Pasaste a la siguiente etapa.',
      creada_en: date(-9),
      oferta: { titulo: 'Líder de diseño', empresa: 'Nube Clara (ejemplo)' },
      evento_calendario: 'https://calendar.google.com/calendar/event?eid=ejemplo-2',
      correos: [],
    },
  ];
  return { ofertas, postulaciones, curriculums, preguntas, entrevistas };
}

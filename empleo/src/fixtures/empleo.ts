import type { CurriculumWire, EntrevistaWire, OfertaWire, PostulacionWire, Question } from '../api/empleo';
// Todas las personas y empresas son inventadas. Las fechas se mueven con la demo.
// Con la forma exacta que envía el servidor (team_backend/empleo_views.py), para que la demo ejercite los adaptadores.
const CUENTA = 'cuenta-demo';
export function fixtures(now = Date.now()) {
  const date = (days: number) => new Date(now + days * 86_400_000).toISOString();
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
  const preguntas: Question[] = [
    {
      id: 'q-equipo',
      kind: 'ask',
      agent: 'empleo',
      agent_label: 'Equipo de empleo',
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
      cuando: date(1),
      etapa: 'Primera conversación',
      con_quien: 'Equipo de Taller Semilla',
      notas: 'Preparar dos ejemplos de proyectos.',
      resultado: '',
      creada_en: date(-1),
    },
  ];
  return { ofertas, postulaciones, curriculums, preguntas, entrevistas };
}

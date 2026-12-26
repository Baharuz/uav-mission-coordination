const net = require('node:net');
const { probeOpenMeteo } = require('../weather-service/current-weather');

const TIMEOUT = 1500;
const SERVICE_LOOKUP = `<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body><get_serviceDetail xmlns="urn:uddi-org:api_v3">
    <serviceKey>uddi:uav.example.test:fleet</serviceKey>
  </get_serviceDetail></soap:Body></soap:Envelope>`;

async function probe(component, check) {
  const started = Date.now();
  const result = await Promise.resolve().then(check).catch(() => false);
  const online = Boolean(result);
  return {
    ...component,
    ...(Array.isArray(result) ? { drones: result } : {}),
    status: online ? 'online' : 'offline',
    latencyMs: Date.now() - started,
    detail: online ? component.success : (component.failure ?? 'Servis yoklaması başarısız')
  };
}

async function checkHttp(url, matches, options = {}) {
  const response = await fetch(url, {
    ...options, redirect: 'error', signal: AbortSignal.timeout(TIMEOUT)
  });
  return response.ok && matches(await response.text());
}

function checkTcp(host, port) {
  return new Promise((resolve, reject) => {
    const socket = net.createConnection({ host, port, timeout: TIMEOUT });
    socket.once('connect', () => { socket.destroy(); resolve(true); });
    socket.once('error', reject);
    socket.once('timeout', () => { socket.destroy(); resolve(false); });
  });
}

function createSystemStatusChecker({ missionService, telemetryClient, env = process.env }) {
  const camel = env.CAMEL_BASE_URL || 'http://127.0.0.1:8081';
  const rabbitHost = env.RABBITMQ_HOST || '127.0.0.1';
  const rabbitPort = Number(env.RABBITMQ_PORT || 5672);
  const definitions = [
    [{ id: 'api-gateway', name: 'API Gateway', category: 'API', protocol: 'HTTP / REST',
      endpoint: '/api/system/status', repoPath: 'services/api-gateway', success: 'API Gateway yanıt verdi' },
    () => true],
    [{ id: 'mission-service', name: 'Mission Service ve PostgreSQL', category: 'Uygulama', protocol: 'HTTP / PostgreSQL',
      endpoint: '/health', repoPath: 'services/mission-service', success: 'Veritabanı bağlantısı doğrulandı' },
    () => checkHttp(missionService + '/health', body => JSON.parse(body).status === 'ok')],
    [{ id: 'open-meteo', name: 'Open-Meteo', category: 'Harici API', protocol: 'HTTPS / JSON',
      endpoint: 'api.open-meteo.com/v1/forecast', repoPath: 'services/weather-service',
      success: 'Hava kodu, yağış ve 10, 80, 120 m rüzgâr alanları doğrulandı.',
      failure: 'Hava verisi doğrulanamadı. Görev kontrolü weather_unavailable uyarısıyla devam eder.' },
    () => probeOpenMeteo(TIMEOUT)],
    [{ id: 'grpc-telemetry', name: 'Telemetri Servisi', category: 'Uygulama', protocol: 'gRPC / Protobuf',
      endpoint: 'TelemetryService.GetDrones', repoPath: 'services/telemetry-service', success: 'GetDrones yanıtı alındı' },
    () => new Promise((resolve, reject) => {
      telemetryClient.GetDrones({}, { deadline: Date.now() + TIMEOUT }, (error, response) => {
        if (error) return reject(error);
        resolve(Array.isArray(response?.drones) ? response.drones : false);
      });
    })],
    [{ id: 'soap-wsdl', name: 'Apache Camel · SOAP/WSDL', category: 'Entegrasyon', protocol: 'SOAP 1.1 / WSDL',
      endpoint: '/soap/fleet.wsdl', repoPath: 'services/integration-service', success: 'Fleet WSDL sözleşmesi erişilebilir' },
    () => checkHttp(camel + '/soap/fleet.wsdl', body => body.includes('FleetSoapBinding'))],
    [{ id: 'uddi-registry', name: 'UDDI Servis Keşfi', category: 'Entegrasyon', protocol: 'UDDI v3 / SOAP',
      endpoint: '/uddi/inquiry', repoPath: 'services/integration-service', success: 'Fleet kaydı bulundu' },
    () => checkHttp(camel + '/uddi/inquiry', body => body.includes('serviceDetail') && body.includes('fleet.wsdl'), {
      method: 'POST', headers: { 'Content-Type': 'text/xml' }, body: SERVICE_LOOKUP
    })],
    [{ id: 'rabbitmq', name: 'RabbitMQ', category: 'Entegrasyon', protocol: 'AMQP / TCP',
      endpoint: 'AMQP', repoPath: 'services/integration-service', success: 'Broker TCP portu erişilebilir' },
    () => checkTcp(rabbitHost, rabbitPort)]
  ];
  const flowDefinitions = [
    ['soap-rest-soap', 'SOAP → REST → SOAP', [
      ['soap-wsdl', 'GetFleet'], ['api-gateway', 'GET /api/fleet'], ['mission-service', 'PostgreSQL']
    ]],
    ['rabbitmq-telemetry', 'RabbitMQ → Camel → Telemetri', [
      ['rabbitmq', 'AMQP'], ['soap-wsdl', 'Camel'], ['grpc-telemetry', 'gRPC']
    ]],
    ['mission-preflight', 'Görev → Open-Meteo → Pre-Flight', [
      ['api-gateway', 'GET /api/missions/:id/preflight', 'Görev'],
      ['open-meteo', 'HTTPS / JSON', 'Open-Meteo'],
      ['mission-service', 'flight-envelope.js', 'Pre-Flight']
    ], 'Yoklama servis erişimini ölçer. Görev başlatmaz. Hava verisi yoksa kontrol dikkat uyarısıyla sürer.'],
    ['uddi-discovery', 'UDDI → WSDL → SOAP', [
      ['uddi-registry', 'get_serviceDetail'], ['soap-wsdl', 'WSDL / SOAP']
    ]]
  ];

  return async role => {
    const components = await Promise.all(definitions.map(([component, check]) => probe(component, check)));
    const status = new Map(components.map(component => [component.id, component.status]));
    const online = components.filter(component => component.status === 'online').length;
    const flows = flowDefinitions.map(([id, title, nodes, description]) => {
      const available = nodes.filter(([componentId]) => status.get(componentId) === 'online').length;
      return {
        id, title, subtitle: 'Bileşen erişilebilirliği',
        status: available === nodes.length ? 'online' : available ? 'degraded' : 'offline',
        description: description ?? 'Durum, akıştaki servislerin yoklama sonuçlarına dayanır.',
        steps: nodes.map(([componentId, protocol, label = protocol]) => ({ componentId, label, protocol }))
      };
    });
    const grpcDrones = components.find(component => component.id === 'grpc-telemetry')?.drones || [];
    return { checkedAt: new Date().toISOString(), role, grpcDrones, flows,
      components: components.map(({ drones, success, failure, ...component }) => component),
      summary: { total: components.length, online, degraded: 0, offline: components.length - online } };
  };
}

module.exports = { createSystemStatusChecker };

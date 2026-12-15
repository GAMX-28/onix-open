import UIKit
import Capacitor
import SwiftUI
import CryptoKit
#if canImport(AlarmKit)
import AlarmKit
#endif

// Ónix: igual que los bancos, al salir de la app (o al abrir el selector de apps) se tapa todo con los ojos, para que
// la foto que guarda iOS no enseñe tus cosas. Lo copia PREPARAR.command; no lo edites en ios/ (se reemplaza).
class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    private var tapa: UIView?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options connectionOptions: UIScene.ConnectionOptions) {
        guard let windowScene = scene as? UIWindowScene else { return }

        window = UIWindow(windowScene: windowScene)
        window?.rootViewController = OnixViewController()     // el de Capacitor, más los plugins propios de Ónix
        window?.makeKeyAndVisible()

        SceneDelegateProxy.shared.scene(scene, willConnectTo: session, options: connectionOptions)
    }

    func scene(_ scene: UIScene, openURLContexts URLContexts: Set<UIOpenURLContext>) {
        SceneDelegateProxy.shared.scene(scene, openURLContexts: URLContexts)
    }

    func scene(_ scene: UIScene, continue userActivity: NSUserActivity) {
        SceneDelegateProxy.shared.scene(scene, continue: userActivity)
    }

    func sceneWillResignActive(_ scene: UIScene) {
        taparPantalla()
    }

    func sceneDidEnterBackground(_ scene: UIScene) {
        taparPantalla()
        // la app se fue al fondo: al volver (o al abrirla de nuevo) Ónix pide Face ID. Se marca aquí, en nativo,
        // porque el JavaScript a veces ya no alcanza a correr. Es la misma llave que usa @capacitor/preferences.
        UserDefaults.standard.set("1", forKey: "CapacitorStorage.onix_salio")
    }

    func sceneDidBecomeActive(_ scene: UIScene) {
        guard let t = tapa else { return }
        tapa = nil
        UIView.animate(withDuration: 0.2, delay: 0, options: [.curveEaseOut], animations: { t.alpha = 0 }) { _ in
            t.removeFromSuperview()
        }
    }

    private func taparPantalla() {
        guard tapa == nil, let w = window else { return }
        let v = UIView(frame: w.bounds)
        v.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        v.backgroundColor = .systemBackground                     // blanco en claro, negro en oscuro
        let lado: CGFloat = 26, sep: CGFloat = 22
        for k in [-1.0, 1.0] {
            let ojo = UIView(frame: CGRect(x: 0, y: 0, width: lado, height: lado))
            ojo.layer.cornerRadius = lado / 2
            ojo.backgroundColor = .label                          // negros en claro, blancos en oscuro
            ojo.center = CGPoint(x: w.bounds.midX + CGFloat(k) * (lado + sep) / 2, y: w.bounds.midY)
            ojo.autoresizingMask = [.flexibleLeftMargin, .flexibleRightMargin, .flexibleTopMargin, .flexibleBottomMargin]
            v.addSubview(ojo)
        }
        w.addSubview(v)
        tapa = v
    }
}


// ======================================================================= plugins propios de Ónix
// Van en este mismo archivo porque es el único que PREPARAR.command copia y que ya está en el proyecto de Xcode.

class OnixViewController: CAPBridgeViewController {
    override open func capacitorDidLoad() {
        // normalmente ya los cargó Capacitor por packageClassList (PREPARAR); si no, se registran aquí
        if bridge?.plugin(withName: "OnixAlarmas") == nil { bridge?.registerPluginInstance(OnixAlarmasPlugin()) }
    }
}

// Las alarmas y timers de Ónix como alarmas de verdad del iPhone (AlarmKit, iOS 26): suenan con el cel en silencio,
// en modo enfoque y bloqueado, a pantalla completa y con «Detener», igual que las de Reloj. La app le pasa a
// sincronizar() la lista completa de lo que viene (de /app/inicio) y aquí se deja el iPhone igual: se cancela lo que
// ya no está y se programa lo nuevo. El id de cada alarma sale de su id en Ónix y su hora (si cambia la hora, es otra).
#if canImport(AlarmKit)
@available(iOS 26.0, *)
struct OnixAlarmaMeta: AlarmMetadata {
    var titulo: String = ""
}
#endif

@objc(OnixAlarmasPlugin)
public class OnixAlarmasPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "OnixAlarmasPlugin"
    public let jsName = "OnixAlarmas"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "estado", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "pedirPermiso", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "sincronizar", returnType: CAPPluginReturnPromise),
    ]

    static func uuid(_ texto: String) -> UUID {
        var b = Array(SHA256.hash(data: Data(texto.utf8)).prefix(16))
        b[6] = (b[6] & 0x0F) | 0x50          // UUID versión 5 (sacado de un nombre)
        b[8] = (b[8] & 0x3F) | 0x80
        return UUID(uuid: (b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7], b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15]))
    }

    @objc func estado(_ call: CAPPluginCall) {
        #if canImport(AlarmKit)
        if #available(iOS 26.0, *) {
            call.resolve(["disponible": true, "permiso": Self.nombre(AlarmManager.shared.authorizationState)])
            return
        }
        #endif
        call.resolve(["disponible": false, "permiso": "no"])
    }

    @objc func pedirPermiso(_ call: CAPPluginCall) {
        #if canImport(AlarmKit)
        if #available(iOS 26.0, *) {
            Task {
                let s = (try? await AlarmManager.shared.requestAuthorization()) ?? .denied
                call.resolve(["permiso": Self.nombre(s)])
            }
            return
        }
        #endif
        call.resolve(["permiso": "no"])
    }

    @objc func sincronizar(_ call: CAPPluginCall) {
        #if canImport(AlarmKit)
        if #available(iOS 26.0, *) {
            let lista = call.getArray("alarmas", JSObject.self) ?? []
            Task { await self.sincronizarAlarmKit(lista, call) }
            return
        }
        #endif
        call.resolve(["programadas": 0, "disponible": false])
    }

    #if canImport(AlarmKit)
    @available(iOS 26.0, *)
    static func nombre(_ s: AlarmManager.AuthorizationState) -> String {
        switch s {
        case .authorized: return "si"
        case .denied: return "no"
        default: return "falta"
        }
    }

    @available(iOS 26.0, *)
    func sincronizarAlarmKit(_ lista: [JSObject], _ call: CAPPluginCall) async {
        let m = AlarmManager.shared
        var permiso = m.authorizationState
        if permiso == .notDetermined { permiso = (try? await m.requestAuthorization()) ?? .denied }
        guard permiso == .authorized else { call.resolve(["programadas": 0, "permiso": Self.nombre(permiso)]); return }

        var quiero: [UUID: (Date, String)] = [:]
        let pronto = Date().addingTimeInterval(2)
        for a in lista.prefix(40) {                          // las 40 más próximas bastan
            guard let id = a["id"] as? String, let ms = a["fecha"] as? Double else { continue }
            let fecha = Date(timeIntervalSince1970: ms / 1000)
            if fecha <= pronto { continue }
            let titulo = (a["titulo"] as? String) ?? "Alarma"
            quiero[Self.uuid("onix|\(id)|\(Int(ms / 1000))")] = (fecha, titulo)
        }
        let hay = Set(((try? m.alarms) ?? []).map { $0.id })
        for id in hay where quiero[id] == nil { try? m.cancel(id: id) }      // ya no está en Ónix (la quitaste o ya pasó)

        var nuevas = 0
        var errores: [String] = []
        for (id, (fecha, titulo)) in quiero where !hay.contains(id) {
            let detener = AlarmButton(text: "Detener", textColor: .white, systemImageName: "stop.circle")
            let alerta = AlarmPresentation.Alert(title: LocalizedStringResource(String.LocalizationValue(titulo)), stopButton: detener)
            let atributos = AlarmAttributes<OnixAlarmaMeta>(presentation: AlarmPresentation(alert: alerta),
                                                             metadata: OnixAlarmaMeta(titulo: titulo),
                                                             tintColor: Color(red: 0.72, green: 0.63, blue: 1.0))
            let config = AlarmManager.AlarmConfiguration<OnixAlarmaMeta>(schedule: .fixed(fecha), attributes: atributos)
            do { _ = try await m.schedule(id: id, configuration: config); nuevas += 1 }
            catch { errores.append(error.localizedDescription) }
        }
        call.resolve(["programadas": quiero.count, "nuevas": nuevas, "errores": errores, "permiso": "si"])
    }
    #endif
}

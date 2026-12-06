//
//  ImplaceApp.swift
//  Implace
//
//  The pharmacist's counter on the iPad: the same steps, words and server as the web app
//  (https://implace.xyz), drawn natively for the 11" iPad Pro. See Config.swift for the launch
//  arguments the tests and local development use.
//

import SwiftUI

@main
struct ImplaceApp: App {
    init() {
        Fonts.register()
        UITextField.appearance().tintColor = UIColor(red: 0x0F / 255, green: 0x53 / 255, blue: 0x45 / 255, alpha: 1)
    }

    var body: some Scene {
        WindowGroup {
            CounterView(model: CounterModel())
        }
    }
}

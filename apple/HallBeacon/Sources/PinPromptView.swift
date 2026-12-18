import SwiftUI

struct PinPromptView: View {
    let onVerify: (String) -> Bool
    let onSuccess: () -> Void
    @Environment(\.dismiss) private var dismiss

    @State private var pinInput = ""
    @State private var errorText: String?
    @FocusState private var isFocused: Bool

    var body: some View {
        NavigationStack {
            VStack(spacing: 20) {
                Image(systemName: "lock.shield")
                    .font(.system(size: 44))
                    .foregroundStyle(.blue)

                Text("Unlock App Management")
                    .font(.title2.bold())

                Text("Enter the local Admin PIN to change rooms or server settings.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)

                SecureField("Admin PIN", text: $pinInput)
                    .keyboardType(.numberPad)
                    .textFieldStyle(.roundedBorder)
                    .frame(maxWidth: 260)
                    .focused($isFocused)
                    .onSubmit(submit)

                if let errorText {
                    Text(errorText)
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(.red)
                }

                Button("Unlock", action: submit)
                    .buttonStyle(.borderedProminent)
                    .controlSize(.large)
                    .disabled(pinInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
            .padding(32)
            .onAppear {
                isFocused = true
            }
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
            }
        }
    }

    private func submit() {
        if onVerify(pinInput) {
            dismiss()
            onSuccess()
        } else {
            errorText = "Incorrect PIN. Please try again."
            pinInput = ""
        }
    }
}
